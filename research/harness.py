"""Research harness: A/B tests of candidate changes to the stat and points models, run as background jobs
that keep going after the research session that started them ends.

Nothing here touches the live models: candidate inputs are extra columns added to a copy of the cached
training rows, and candidate settings are changed copies of each recipe. models/, nbaline/ and the
database are only read.

    python -m research.harness status                                # the current job and free memory
    python -m research.harness launch NAME MODULE:FUNCTION [JSON]    # start a job in the background

A job is any function; research/jobs.py has the A/B tests (ab_stats for the 25 stat models, ab_points for
Points). Results go to experiments/research/NAME.csv, the job's output to experiments/research/logs/NAME.log.
"""
import argparse
import ctypes
import importlib
import json
import os
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

import stat_models as SM
from nbaline import features as F
from nbaline.evaluate import crps
from nbaline.modeling import Config, Pipeline
from nbaline.paths import EXPERIMENTS
from nbaline.recipes import points_recipe, stat_recipe

ROOT = Path(__file__).resolve().parent.parent
OUT = EXPERIMENTS / "research"
STATE = Path(__file__).resolve().parent / "state.json"

TUNE = [2023, 2024]          # decide on these seasons (2023-24, 2024-25), as every input group has
CHECK = [2025, 2026]         # then make sure it isn't worse on these (2025-26, 2026-27 so far)
POINTS_TUNE = [2022, 2023, 2024]
SCREEN = [2024]              # one season, for a quick look before the full test
SCREEN_KEYS = ["XFGA", "X3PA", "REB", "AST", "PRA", "PA", "TOV", "FG3M"]
MIN_FREE_GB = 2.5            # memory a job needs before it starts: each worker holds a copy of the rows
AT_ONCE = 2                  # training workers at a time (the PC has 16 GB and a 6 GB GPU)

Change = Callable[[Config, str], Config | None]   # (a stat's recipe, its key) -> the changed recipe, or None to skip it
Columns = Callable[[pd.DataFrame, list[str]], pd.DataFrame]   # (training rows, stats) -> extra input columns, same index


# ---------------------------------------------------------------- the A/B tests
def ab_stats(name: str, change: Change, keys: list[str] | None = None, folds: list[int] = TUNE,
             columns: Columns | None = None, at_once: int = AT_ONCE) -> pd.DataFrame:
    """Each stat's current recipe (before) against change(recipe, key) (after), trained on the seasons before
    each fold and scored on it: Brier at his usual line (floor of his recent-weighted average + 0.5), with a
    95% interval that resamples whole nights, as stat_models.ab_test does. Saves OUT/<name>.csv."""
    ev = pd.read_csv(EXPERIMENTS / "stat_models.csv").set_index("key")
    keys = [k for k in (keys or F.OTHER_STATS) if k in ev.index]
    df = F.load_features()
    extra = columns(df, keys) if columns is not None else None
    cfgs = {}
    for key in keys:
        before = stat_recipe(key, ev.loc[key]["dist"])
        after = change(before, key)
        if after is not None:
            cfgs[key] = (before, after)
    rows = _needed(df, extra, SM._columns([c for pair in cfgs.values() for c in pair], list(cfgs)))
    del df, extra
    scored = {}
    with SM.training_workers(rows, at_once) as pool:
        futures = {pool.submit(_score, key, S, cfg, ev.loc[key]["dist"]): (key, S, i)
                   for key, pair in cfgs.items() for S in folds for i, cfg in enumerate(pair)}
        for job in SM.as_completed(futures):
            key, S, i = futures[job]
            scored[(key, S, i)] = job.result()
            print(f"  {SM.NAMES[key]:<22} {S} {'after' if i else 'before'}: Brier {scored[(key, S, i)]['brier']:.4f}",
                  flush=True)
    res = pd.DataFrame([_verdict(key, [scored[(key, S, 0)] for S in folds], [scored[(key, S, 1)] for S in folds])
                        for key in cfgs]).sort_values("change")
    res.insert(2, "folds", "-".join(map(str, folds)))
    _save(res, name)
    return res


def _score(key: str, S: int, cfg: Config, dist: str) -> dict:
    """In a training worker: one stat's recipe trained on the seasons before S, scored on S."""
    df = SM._ROWS[SM._ROWS[f"Y_{key}"].notna()]
    tr, te = df[df["SEASON"] < S], df[df["SEASON"] == S]
    y = te[f"Y_{key}"].to_numpy(float)
    line = np.floor(te[f"{key}_EWM"].to_numpy(float)) + 0.5
    mu, p = Pipeline(cfg).fit(tr).prob_over(te, line, dist)
    over = (y > line).astype(float)
    return dict(n=len(te), mae=float(np.mean(np.abs(y - mu))), **SM.line_metrics(p, over),
                sq=(np.clip(p, 1e-4, 1 - 1e-4) - over) ** 2, night=te["GAME_DATE"].astype(str).to_numpy())


def _verdict(key: str, old: list[dict], new: list[dict]) -> dict:
    diff = np.concatenate([n["sq"] - o["sq"] for o, n in zip(old, new)])
    lo, hi = SM.night_bootstrap(diff, np.concatenate([o["night"] for o in old]))
    n = sum(o["n"] for o in old)
    avg = lambda runs, m: sum(r[m] * r["n"] for r in runs) / n
    return dict(key=key, stat=SM.NAMES[key], brier=avg(old, "brier"), brier_new=avg(new, "brier"),
                change=float(diff.mean()), ci_low=lo, ci_high=hi, ece=avg(old, "ece"), ece_new=avg(new, "ece"),
                mae=avg(old, "mae"), mae_new=avg(new, "mae"), n=n,
                verdict="better (real)" if hi < 0 else "worse (real)" if lo > 0 else "no clear difference")


def ab_points(name: str, change: Callable[[Config], Config], folds: list[int] = POINTS_TUNE,
              columns: Columns | None = None) -> pd.DataFrame:
    """The points recipe (before) against change(recipe) (after): CRPS per game on each fold, with a 95%
    interval that resamples whole nights. Saves OUT/<name>.csv."""
    df = F.load_features()
    extra = columns(df, ["PTS"]) if columns is not None else None
    before = points_recipe()
    after = change(before)
    df = _needed(df, extra, list(dict.fromkeys(["SEASON", "GAME_DATE", "PTS", *before.features, *after.features])))
    del extra
    diffs, nights, rows = [], [], []
    for S in folds:
        tr, te = df[df["SEASON"] < S], df[df["SEASON"] == S]
        y = te["PTS"].to_numpy(float)
        per = []
        for cfg in (before, after):
            t0 = time.time()
            mu, Q = Pipeline(cfg).fit(tr).predict(te)
            per.append(crps(Q, y))
            print(f"  Points {S} {'after' if cfg is after else 'before'}: CRPS {per[-1].mean():.4f} "
                  f"({time.time() - t0:.0f}s)", flush=True)
        diffs.append(per[1] - per[0])
        nights.append(te["GAME_DATE"].astype(str).to_numpy())
        rows.append(dict(fold=S, crps=per[0].mean(), crps_new=per[1].mean(), n=len(te)))
    diff, night = np.concatenate(diffs), np.concatenate(nights)
    lo, hi = SM.night_bootstrap(diff, night)
    res = pd.DataFrame(rows)
    res.loc[len(res)] = dict(fold="all", crps=float(np.average(res["crps"], weights=res["n"])),
                             crps_new=float(np.average(res["crps_new"], weights=res["n"])), n=int(res["n"].sum()))
    res["change"], res["ci_low"], res["ci_high"] = res["crps_new"] - res["crps"], np.nan, np.nan
    res.loc[res["fold"] == "all", ["ci_low", "ci_high"]] = lo, hi
    res["verdict"] = np.where(res["fold"] == "all", "better (real)" if hi < 0 else "worse (real)" if lo > 0
                              else "no clear difference", "")
    _save(res, name)
    return res


def _needed(df: pd.DataFrame, extra: pd.DataFrame | None, cols: list[str]) -> pd.DataFrame:
    """Just the columns a test reads, with any candidate columns joined on: copying the whole 551-column
    frame to add a few would double the memory a job needs."""
    rows = df[[c for c in cols if c in df]]
    if extra is not None:
        rows = rows.join(extra[[c for c in cols if c in extra and c not in rows]])
    return rows


def _save(res: pd.DataFrame, name: str):
    OUT.mkdir(parents=True, exist_ok=True)
    res.to_csv(OUT / f"{name}.csv", index=False)
    print("\n" + res.drop(columns=[c for c in ("ece", "mae", "mae_new") if c in res]).to_string(
        index=False, float_format=lambda x: f"{x:.4f}"))
    print(f"\nSaved experiments/research/{name}.csv", flush=True)


# ---------------------------------------------------------------- background jobs
_DETACHED, _NEW_GROUP, _BREAKAWAY = 0x00000008, 0x00000200, 0x01000000


def launch(name: str, target: str, args: dict | None = None) -> int:
    """Start target (MODULE:FUNCTION, called with **args) as a background process that outlives this one.
    Refuses while another job runs or when memory is short. Returns the job's process id."""
    state = read_state()
    if state.get("status") == "running" and alive(state.get("pid")):
        sys.exit(f"Job '{state['name']}' is still running (pid {state['pid']}); one job at a time.")
    if (free := free_gb()) < MIN_FREE_GB:
        sys.exit(f"Only {free:.1f} GB of memory free (a job needs {MIN_FREE_GB} GB); not starting.")
    log = OUT / "logs" / f"{name}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-m", "research.harness", "run", name, target, json.dumps(args or {})]
    env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8"}
    with open(log, "w", encoding="utf-8") as out:
        try:
            proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, creationflags=_DETACHED | _NEW_GROUP | _BREAKAWAY)
        except OSError:   # the shell's job object doesn't allow breaking away: start it inside the job
            proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, creationflags=_DETACHED | _NEW_GROUP)
    write_state(name=name, target=target, args=args or {}, pid=proc.pid, status="running",
                started=_now(), log=str(log.relative_to(ROOT)))
    return proc.pid


def run(name: str, target: str, args: dict):
    """The background process: run the job and record how it ended."""
    write_state(**{**read_state(), "pid": os.getpid()})
    t0 = time.time()
    module, func = target.split(":")
    try:
        getattr(importlib.import_module(module), func)(**args)
        write_state(**{**read_state(), "status": "done", "ended": _now(), "minutes": round((time.time() - t0) / 60)})
    except BaseException:
        traceback.print_exc()
        write_state(**{**read_state(), "status": "failed", "ended": _now(),
                       "error": traceback.format_exc().strip().splitlines()[-1]})
        raise


def read_state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def write_state(**state):
    STATE.write_text(json.dumps(state, indent=2))


def alive(pid: int | None) -> bool:
    """Whether a process with this id is still running (Windows)."""
    if not pid:
        return False
    k = ctypes.windll.kernel32
    handle = k.OpenProcess(0x1000, False, int(pid))   # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    code = ctypes.c_ulong()
    k.GetExitCodeProcess(handle, ctypes.byref(code))
    k.CloseHandle(handle)
    return code.value == 259   # STILL_ACTIVE


def free_gb() -> float:
    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                    ("avail", ctypes.c_ulonglong), ("page_total", ctypes.c_ulonglong),
                    ("page_avail", ctypes.c_ulonglong), ("virt_total", ctypes.c_ulonglong),
                    ("virt_avail", ctypes.c_ulonglong), ("ext", ctypes.c_ulonglong)]
    s = Status(length=ctypes.sizeof(Status))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
    return s.avail / 2 ** 30


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def status():
    s = read_state()
    if not s:
        print("No job has run yet.")
    else:
        running = s.get("status") == "running"
        if running and not alive(s.get("pid")):
            s["status"] = "stopped (the process ended without recording a result)"
        print(json.dumps(s, indent=2))
        if running and alive(s.get("pid")):
            mins = (datetime.now() - datetime.fromisoformat(s["started"])).total_seconds() / 60
            print(f"Running for {mins:.0f} minutes. Last lines of {s['log']}:")
            lines = (ROOT / s["log"]).read_text(encoding="utf-8", errors="replace").splitlines()
            print("\n".join(lines[-8:]))
    print(f"Free memory: {free_gb():.1f} GB")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["status", "launch", "run"])
    ap.add_argument("name", nargs="?")
    ap.add_argument("target", nargs="?")
    ap.add_argument("args", nargs="?", default="{}")
    a = ap.parse_args()
    if a.command == "status":
        status()
    elif a.command == "launch":
        print(f"Started '{a.name}' (pid {launch(a.name, a.target, json.loads(a.args))}).")
    else:
        run(a.name, a.target, json.loads(a.args))
