"""Does teammate load (features.WITH_TEAM_LOAD and Points) help on real lines, built the way the app builds them?

Both versions of each model are trained on games before `cut`, with and without the teammate-load inputs and the same
settings otherwise. Then every graded standard line from `cut` on is scored with inputs built from the injury report and
lineups from just before tip-off (predictor.predict_requests). The A/B in TRAINING.md 4o used each game's box score for who
played; this uses what the app knows beforehand, which is the part it couldn't test. Nothing is written to models/ or the
database (it only reads graded lines; it never logs checks).

    python -m research.harness launch retest_team_load research.jobs:retest_team_load '{"cut": "2026-12-10"}'

The intended re-test is run on or after 2026-12-16 with cut 2026-12-10, the first night the live models used it. A dry run
with an earlier cut (the first was 2026-11-29) validates the pipeline and gives a first look; those nights were
inside the A/B's check seasons, so only a cut of 2026-12-10 or later counts as fresh."""
import pickle
import time
import warnings
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

import stat_models as SM
from nbaline import features as F, predictor as P
from nbaline.modeling import Pipeline
from nbaline.paths import EXPERIMENTS
from nbaline.pickem.store import MORE_ONLY_TYPES, _last_seen, db
from nbaline.recipes import points_recipe

WORK = Path(__file__).resolve().parent / "_work"          # trained copies: large, not committed
OUT = EXPERIMENTS / "research"


def graded_lines(cut: str) -> pd.DataFrame:
    """Every graded standard line from `cut` on, seen before its game started, one per player, stat and line."""
    with db() as con:
        ck = pd.read_sql("SELECT * FROM checks WHERE game_date >= ?", con, params=(cut,))
    c = _last_seen(ck[ck["result"].isin(["over", "under"]) & ck["p_over"].notna() & (ck["started"] == 0)])
    c = c[~c["line_type"].isin(MORE_ONLY_TYPES)].copy()
    c["key"] = c["stat"].map(F.NAME_TO_KEY)
    return c[c["key"].isin(set(F.WITH_TEAM_LOAD) | {"PTS"})]


def retest_team_load(cut: str = "2026-12-10", min_lines: int = 1500, min_nights: int = 4):
    warnings.filterwarnings("ignore")
    lines = graded_lines(cut)
    print(f"graded standard lines from {cut} on: {len(lines):,} over {lines['game_date'].nunique()} nights", flush=True)
    print(f"teammate-load inputs shrunk by {P.TEAM_LOAD_SHRINK} (the app's live setting)", flush=True)
    if len(lines) < min_lines or lines["game_date"].nunique() < min_nights:
        print(f"Too few to test (need {min_lines:,} lines and {min_nights} nights): not running.")
        return
    cut_day = pd.Timestamp(cut)
    folder = WORK / f"cut_{cut}"
    folder.mkdir(parents=True, exist_ok=True)
    keys = ["PTS"] + sorted(F.WITH_TEAM_LOAD)

    # 1. both versions of each model, trained before the cut
    ev = pd.read_csv(EXPERIMENTS / "stat_models.csv").set_index("key")
    cfgs = {}
    for key in keys:
        new = points_recipe() if key == "PTS" else SM.final_recipe(key, ev)[0]
        old = replace(new, name=new.name + "_no_load", features=[f for f in new.features if f not in F.TEAM_LOAD])
        cfgs[key] = (new, old)
    df = F.load_features()
    inner = sorted(df["SEASON"].unique())[-2]
    cols = SM._columns([c for pair in cfgs.values() for c in pair], [k for k in keys if k != "PTS"]) + ["PTS"]
    rows = df.loc[df["GAME_DATE"] < cut_day, list(dict.fromkeys(cols))]
    del df
    print(f"training rows through {rows['GAME_DATE'].max().date()}: {len(rows):,}", flush=True)
    for key in keys:
        if (folder / f"new_{key}.pkl").exists():
            continue
        t0 = time.time()
        new_cfg, old_cfg = cfgs[key]
        new, old = Pipeline(new_cfg).fit(rows, inner=inner), Pipeline(old_cfg).fit(rows, inner=inner)
        (folder / f"new_{key}.pkl").write_bytes(pickle.dumps(new))
        (folder / f"old_{key}.pkl").write_bytes(pickle.dumps(old))
        print(f"  {key:6} both trained in {time.time() - t0:.0f}s", flush=True)
    del rows
    new_models = {k: pickle.loads((folder / f"new_{k}.pkl").read_bytes()) for k in keys}
    old_models = {k: pickle.loads((folder / f"old_{k}.pkl").read_bytes()) for k in keys}

    # 2. score the lines as the app would have just before tip-off
    scored = []
    for day, g in lines.groupby("game_date"):
        reqs = [dict(player=r.player, stat=r.stat, line=float(r.line), key=r.key) for r in g.itertuples()]
        errors = []
        built = P.predict_requests(reqs, pd.Timestamp(day), True, True, errors)
        if built is None:
            continue
        X, resolved = built[0], built[1]
        got = {(int(r["pid"]), r["key"], float(r["line"])): i for i, r in enumerate(resolved)}
        for key in keys:
            sub = g[g["key"] == key]
            idx = [got.get((int(r.player_id), key, float(r.line))) for r in sub.itertuples()]
            sub, idx = sub[[i is not None for i in idx]], [i for i in idx if i is not None]
            if not idx:
                continue
            xs, ls = X.iloc[idx], sub["line"].astype(float).tolist()
            _, p_new = new_models[key].prob_over(xs, ls)
            _, p_old = old_models[key].prob_over(xs, ls)
            scored.append(sub.assign(p_new=p_new, p_old=p_old))
        print(f"{day}: {len(g)} lines, couldn't build {len(errors)}", flush=True)
    d = pd.concat(scored)
    d.to_csv(OUT / f"retest_team_load_{cut}.csv", index=False)
    report(d, cut)


def report(d: pd.DataFrame, cut: str):
    """Brier with and without the inputs (negative difference: they help), a 95% range resampling whole player-nights,
    nights better, the confident picks, and the same by stat."""
    y = (d["result"] == "over").astype(float).to_numpy()
    pn, po = d["p_new"].to_numpy(), d["p_old"].to_numpy()
    diff = (pn - y) ** 2 - (po - y) ** 2
    by_player_night = pd.Series(diff).groupby((d["game_date"] + "|" + d["player_id"].astype(str)).to_numpy()).mean()
    boot = [by_player_night.sample(len(by_player_night), replace=True, random_state=s).mean() for s in range(2000)]
    nightly = pd.Series(diff).groupby(d["game_date"].to_numpy()).mean()
    print(f"\n{len(d):,} lines over {d['game_date'].nunique()} nights (from {cut})")
    print(f"Brier with teammate load {((pn - y) ** 2).mean():.4f}, without {((po - y) ** 2).mean():.4f}: difference "
          f"{diff.mean():+.4f}, 95% range [{np.percentile(boot, 2.5):+.4f}, {np.percentile(boot, 97.5):+.4f}] "
          f"(negative = it helps); better on {(nightly < 0).sum()} of {len(nightly)} nights")
    for name, p in (("with load", pn), ("without", po)):
        sure, right = np.maximum(p, 1 - p), np.where(p > 0.5, y == 1, y == 0)
        print(f"  {name:10} right {right.mean():.1%}" + "".join(
            f" | {lo:.0%}+ {right[sure >= lo].mean():.1%} of {(sure >= lo).sum()}" for lo in (0.6, 0.65, 0.7)), flush=True)
    pts = d["key"].to_numpy() == "PTS"
    for name, mask in (("Points", pts), ("the 17 stat models", ~pts)):
        if mask.any():
            print(f"  {name}: difference {diff[mask].mean():+.4f} on {mask.sum():,} lines "
                  f"(mean projection chance {pn[mask].mean():.3f} with, {po[mask].mean():.3f} without)")
    print("\nby stat (Brier difference; negative = it helps):")
    print(pd.DataFrame({"stat": d["stat"].to_numpy(), "diff": diff}).groupby("stat")["diff"].agg(["size", "mean"])
          .sort_values("mean").round(4).to_string(), flush=True)


def tm_mismatch(cut: str = "2026-11-29"):
    """How much the app's pre-game estimate of the teammate-load inputs costs. The same trained model (the dry run's, trained
    before `cut`) scores each graded line twice: with the inputs as the app builds them before tip-off, and with those
    inputs replaced by the real ones from the box score. Same model, same lines, only the teammate-load columns differ,
    so this is far less noisy than comparing models."""
    warnings.filterwarnings("ignore")
    P.TEAM_LOAD_SHRINK = 1.0   # measure the inputs as built, before the live shrink the app now applies (nbaline/predictor.py)
    F.WEIGHT_BY_PRESENCE = False   # and before the live weighting by chance of playing (nbaline/features.py)
    folder = WORK / f"cut_{cut}"
    keys = ["PTS"] + sorted(F.WITH_TEAM_LOAD)
    models = {k: pickle.loads((folder / f"new_{k}.pkl").read_bytes()) for k in keys}
    lines = graded_lines(cut)
    df = F.load_features()
    actual = df.loc[df["GAME_DATE"] >= pd.Timestamp(cut), ["PLAYER_ID", "GAME_DATE", *F.TEAM_LOAD]].copy()
    actual["GAME_DATE"] = actual["GAME_DATE"].astype("datetime64[ns]")
    actual = actual.set_index(["PLAYER_ID", "GAME_DATE"])
    del df
    out, tips, truths = [], [], []
    for day, g in lines.groupby("game_date"):
        reqs = [dict(player=r.player, stat=r.stat, line=float(r.line), key=r.key) for r in g.itertuples()]
        built = P.predict_requests(reqs, pd.Timestamp(day), True, True, [])
        if built is None:
            continue
        X, resolved = built[0], built[1]
        got = {(int(r["pid"]), r["key"], float(r["line"])): i for i, r in enumerate(resolved)}
        for key in keys:
            sub = g[g["key"] == key]
            idx = [got.get((int(r.player_id), key, float(r.line))) for r in sub.itertuples()]
            sub, idx = sub[[i is not None for i in idx]], [i for i in idx if i is not None]
            if not idx:
                continue
            xs = X.iloc[idx].copy()
            when = pd.DatetimeIndex([pd.Timestamp(day)] * len(sub)).astype("datetime64[ns]")
            real = actual.reindex(pd.MultiIndex.from_arrays([sub["player_id"].astype(int).to_numpy(), when]))
            ok = real.notna().all(axis=1).to_numpy()
            if not ok.any():
                continue
            sub, xs, real = sub[ok], xs[ok], real[ok]
            truth = xs.copy()
            truth[F.TEAM_LOAD] = real.to_numpy()
            ls = sub["line"].astype(float).tolist()
            _, p_tip = models[key].prob_over(xs, ls)
            _, p_real = models[key].prob_over(truth, ls)
            out.append(sub.assign(p_tip=p_tip, p_real=p_real))
            tips.append(xs[F.TEAM_LOAD].reset_index(drop=True))
            truths.append(real.reset_index(drop=True))
        print(f"{day}: done", flush=True)
    d = pd.concat(out)
    d.to_csv(OUT / f"tm_mismatch_{cut}.csv", index=False)
    y = (d["result"] == "over").astype(float).to_numpy()
    pt, pr = d["p_tip"].to_numpy(), d["p_real"].to_numpy()
    diff = (pt - y) ** 2 - (pr - y) ** 2
    night = (d["game_date"] + "|" + d["player_id"].astype(str)).to_numpy()
    per = pd.Series(diff).groupby(night).mean()
    boot = [per.sample(len(per), replace=True, random_state=s).mean() for s in range(2000)]
    print(f"\n{len(d):,} lines over {d['game_date'].nunique()} nights")
    print(f"chance of More: typical gap between pre-game and real inputs {np.abs(pt - pr).mean():.4f} "
          f"(95th percentile {np.percentile(np.abs(pt - pr), 95):.3f})")
    print(f"Brier with pre-game inputs {((pt - y) ** 2).mean():.4f}, with the real ones {((pr - y) ** 2).mean():.4f}: "
          f"difference {diff.mean():+.5f}, 95% range [{np.percentile(boot, 2.5):+.5f}, {np.percentile(boot, 97.5):+.5f}] "
          f"(positive = estimating the inputs costs accuracy)")
    ta, tb = pd.concat(tips), pd.concat(truths)
    print("how close each pre-game input is to the real one (correlation, share within 10% of the spread):")
    for c in F.TEAM_LOAD:
        print(f"  {c:12} corr {np.corrcoef(ta[c], tb[c])[0, 1]:.3f}")


def tm_attenuation(cut: str = "2026-11-29", scales: tuple = (0.0, 0.5, 0.75, 0.9, 1.0, 1.1)):
    """Would trusting the pre-game teammate-load estimate a bit less help? The dry run's models score each graded line with the
    teammate-load inputs multiplied by each scale (1.0 = as the app builds them, 0 = no teammate load). Same model, same lines, only the
    scale differs. Reports Brier by scale, the paired difference from 1.0 with a 95% range over whole nights, and the same on each half of
    the nights, because choosing the scale on the same nights it is scored on would flatter it."""
    warnings.filterwarnings("ignore")
    P.TEAM_LOAD_SHRINK = 1.0   # measure the inputs as built, before the live shrink the app now applies (nbaline/predictor.py)
    F.WEIGHT_BY_PRESENCE = False   # and before the live weighting by chance of playing (nbaline/features.py)
    folder = WORK / f"cut_{cut}"
    keys = ["PTS"] + sorted(F.WITH_TEAM_LOAD)
    models = {k: pickle.loads((folder / f"new_{k}.pkl").read_bytes()) for k in keys}
    lines = graded_lines(cut)
    parts = []
    for day, g in lines.groupby("game_date"):
        reqs = [dict(player=r.player, stat=r.stat, line=float(r.line), key=r.key) for r in g.itertuples()]
        built = P.predict_requests(reqs, pd.Timestamp(day), True, True, [])
        if built is None:
            continue
        X, resolved = built[0], built[1]
        got = {(int(r["pid"]), r["key"], float(r["line"])): i for i, r in enumerate(resolved)}
        for key in keys:
            sub = g[g["key"] == key]
            idx = [got.get((int(r.player_id), key, float(r.line))) for r in sub.itertuples()]
            sub, idx = sub[[i is not None for i in idx]], [i for i in idx if i is not None]
            if not idx:
                continue
            ls = sub["line"].astype(float).tolist()
            out = sub[["game_date", "player_id", "stat", "result"]].copy()
            for s in scales:
                xs = X.iloc[idx].copy()
                xs[F.TEAM_LOAD] = xs[F.TEAM_LOAD].to_numpy() * s
                out[f"p_{s}"] = models[key].prob_over(xs, ls)[1]
            parts.append(out)
        print(f"{day}: done", flush=True)
    d = pd.concat(parts)
    d.to_csv(OUT / f"tm_attenuation_{cut}.csv", index=False)
    y = (d["result"] == "over").astype(float).to_numpy()
    nights = sorted(d["game_date"].unique())
    halves = {"first half": d["game_date"].isin(nights[: len(nights) // 2]).to_numpy(), "second half": d["game_date"].isin(nights[len(nights) // 2:]).to_numpy()}
    print(f"\n{len(d):,} lines over {len(nights)} nights")
    print("scale   Brier   minus scale 1.0 (95% range over nights)       first half   second half")
    base = (d["p_1.0"].to_numpy() - y) ** 2
    for s in scales:
        b = (d[f"p_{s}"].to_numpy() - y) ** 2
        diff = pd.Series(b - base).groupby(d["game_date"].to_numpy()).mean()
        rng = np.random.default_rng(0)
        boots = [diff.sample(len(diff), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(1000)]
        h = [float((b - base)[m].mean()) for m in halves.values()]
        print(f"{s:5}  {b.mean():.4f}   {(b - base).mean():+.5f} [{np.percentile(boots, 2.5):+.5f}, {np.percentile(boots, 97.5):+.5f}]      {h[0]:+.5f}    {h[1]:+.5f}", flush=True)
