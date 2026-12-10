"""Teammate load that counts each rotation teammate by his chance of playing, instead of as playing for sure.

The app builds tonight's teammate load (features._expected_team_load) from every player on the team who isn't listed Out or Doubtful, counted
in full. But rotation players on the report as Questionable sit about 44% of the time, and ones not on it at all sit 4.7% (a lot more when they
played little or missed recent games; research/unreported_absences.py). Here each teammate j contributes P(plays) x his usual production, where
P(plays) = 1 - P(sits) from:
  - the report's tag: Questionable, Probable or Available get their own rate;
  - not on the report: a logistic regression on what's known before the game (did he miss the team's last game, minutes in his last game, how many of
    the team's last 10 he missed, his usual minutes).
The rates are fit on days before `cut` only, so the real lines scored afterwards are unseen. This was the research copy: it replaces
features._expected_team_load for the run and puts it back. Since 2026-12-10 the same weighting is in the app (features._presence, WEIGHT_BY_PRESENCE,
with the rates for cut 2026-11-29 as constants); this script still measures it against the unweighted inputs by switching the app's own off.

Scored like the shrinkage test (research/retest_team_load.tm_attenuation): the dry run's models, the same graded lines from `cut` on, inputs built
as the app builds them before tip-off, with the teammate-load inputs (a) as the app builds them, (b) shrunk to 0.75, (c) built from the weighted
presence, (d) weighted and then shrunk to 0.9 and 0.75.
    python -m research.harness launch expected_presence research.jobs:expected_presence"""
import pickle
import warnings

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

import nbaline.features as F
import nbaline.predictor as P
from research.retest_team_load import OUT, WORK, graded_lines

STATUS: dict = {}          # player id -> the tag on tonight's report, filled while predictions are built
LISTED = ("Questionable", "Probable", "Available")
FEATURES = ["missed_last", "min_last_under_15", "min_last", "missed10", "usual_min"]


def design(streak, min_last, missed10, usual_min) -> pd.DataFrame:
    """The facts known before tip-off that the not-on-the-report model uses, scaled to about 0-1."""
    streak, min_last = np.asarray(streak, float), np.asarray(min_last, float)
    return pd.DataFrame({"missed_last": (streak == 0).astype(float), "min_last_under_15": (min_last < 15).astype(float),
                         "min_last": np.clip(min_last, 0, 40) / 40, "missed10": np.asarray(missed10, float) / 10,
                         "usual_min": np.asarray(usual_min, float) / 36})


def fit_rates(cut: str) -> dict:
    d = pd.read_csv(OUT / "unreported_absences_rows.csv", parse_dates=["date"])
    d = d[d["date"] < pd.Timestamp(cut)].copy()
    d["sat"] = ~d["played"].astype(bool)
    rates = {s: float(d.loc[d["listed"] == s, "sat"].mean()) for s in LISTED}
    u = d[d["listed"] == "not listed"]
    X = design(u["streak"], u["min_last"].fillna(u["usual_min"]), u["missed10"], u["usual_min"])
    model = LogisticRegression(C=1.0, max_iter=1000).fit(X, u["sat"].astype(int))
    print(f"rates fit on {d['date'].nunique()} days before {cut}: Questionable sat {rates['Questionable']:.1%}, Probable {rates['Probable']:.1%}, "
          f"Available {rates['Available']:.1%}; not listed {u['sat'].mean():.1%} of {len(u):,} (model weights "
          f"{dict(zip(FEATURES, model.coef_[0].round(2)))})", flush=True)
    return dict(listed=rates, model=model)


def presence(before: pd.DataFrame, team: str, when, ids, predicted: set, rates: dict) -> pd.Series:
    """Chance each of `ids` plays tonight, from the report tag and what happened over the team's last 10 games."""
    tg = (before.loc[before["TEAM_ID"] == team, ["GAME_ID", "GAME_DATE"]].drop_duplicates("GAME_ID")
          .nlargest(10, "GAME_DATE")["GAME_ID"].tolist())
    appeared = before[before["GAME_ID"].isin(tg) & (before["MIN"] > 0)].groupby("PLAYER_ID")["GAME_ID"].agg(set)
    last = before.groupby("PLAYER_ID").tail(1).set_index("PLAYER_ID")["MIN"]
    weights = {}
    for pid in ids:
        if pid in predicted:
            weights[pid] = 1.0                       # he's one of the lines being predicted: playing
            continue
        status = STATUS.get(pid)
        if status in rates["listed"]:
            weights[pid] = 1 - rates["listed"][status]
            continue
        ap = appeared.get(pid, set())
        streak = 0
        for g in tg:
            if g in ap:
                streak += 1
            else:
                break
        missed10 = len(tg) - len(ap & set(tg))
        usual = float(before.loc[before["PLAYER_ID"] == pid, "MIN"].tail(10).mean())
        min_last = float(last.get(pid, usual)) if last.get(pid, np.nan) == last.get(pid, np.nan) else usual
        sit = float(rates["model"].predict_proba(design([streak], [min_last], [missed10], [usual]))[0, 1])
        weights[pid] = 1 - sit
    return pd.Series(weights, dtype=float)


def patched(rates: dict):
    """features._expected_team_load with each teammate counted by his chance of playing."""
    def expected_team_load(q: pd.DataFrame, gid: str, outs: set, official: set, statuses: dict | None = None):
        here = q.index[q["GAME_ID"] == gid]
        for team in q.loc[here, "TEAM_ID"].unique():
            rows = here[q.loc[here, "TEAM_ID"] == team]
            when, season = q.at[rows[0], "GAME_DATE"], q.at[rows[0], "SEASON"]
            before = q[q["GAME_DATE"] < when]
            last = before.groupby("PLAYER_ID").tail(1)
            on_team = last.loc[(last["TEAM_ID"] == team) & (last["SEASON"] == season), "PLAYER_ID"]
            recent_games = (before.loc[before["TEAM_ID"] == team, ["GAME_ID", "GAME_DATE"]].drop_duplicates("GAME_ID")
                            .nlargest(F.GUESS_OUT_AFTER, "GAME_DATE")["GAME_ID"])
            lately = set(before.loc[before["GAME_ID"].isin(recent_games), "PLAYER_ID"])
            guess = (gid, team) not in official
            playing = {pid for pid in on_team if pid not in outs and (not guess or pid in lately)}
            predicted = set(q.loc[rows, "PLAYER_ID"])
            playing |= predicted
            usual = (before[before["PLAYER_ID"].isin(playing)].groupby("PLAYER_ID").tail(10)
                     .groupby("PLAYER_ID")[list(F.TEAM_LOAD_STATS)].mean())
            usual = usual[usual["MIN"] >= F.ROTATION_MIN]
            w = presence(before, team, when, list(usual.index), predicted, rates)
            for r in rows:
                mates = usual.drop(index=q.at[r, "PLAYER_ID"], errors="ignore")
                wm = w.reindex(mates.index).fillna(1.0)
                for x in F.TEAM_LOAD_STATS:
                    q.at[r, f"TM_{x}"] = float((mates[x] * wm).sum())
    return expected_team_load


def build(reqs: list, day: str, rates: dict | None):
    """The app's inputs for these lines on this day, with the weighted teammate load when `rates` is given."""
    original_load, original_info = F._expected_team_load, P._injury_info

    def info(game, team, opp, roster, names):
        found = original_info(game, team, opp, roster, names)
        if found:
            STATUS.update({pid: status for pid, (status, _) in found["listed"].items()})
        return found
    STATUS.clear()
    P._injury_info = info
    if rates is not None:
        F._expected_team_load = patched(rates)
    try:
        return P.predict_requests(reqs, pd.Timestamp(day), True, True, [])
    finally:
        F._expected_team_load, P._injury_info = original_load, original_info


def run(cut: str = "2026-11-29"):
    warnings.filterwarnings("ignore")
    P.TEAM_LOAD_SHRINK = 1.0   # measure the inputs as built, before the live shrink the app now applies (nbaline/predictor.py)
    F.WEIGHT_BY_PRESENCE = False   # and before the live weighting by chance of playing (nbaline/features.py)
    rates = fit_rates(cut)
    folder = WORK / f"cut_{cut}"
    keys = ["PTS"] + sorted(F.WITH_TEAM_LOAD)
    models = {k: pickle.loads((folder / f"new_{k}.pkl").read_bytes()) for k in keys}
    lines = graded_lines(cut)
    variants = {"as now": (False, 1.0), "as now x0.75": (False, 0.75), "weighted": (True, 1.0), "weighted x0.9": (True, 0.9),
                "weighted x0.75": (True, 0.75)}
    parts = []
    for day, g in lines.groupby("game_date"):
        reqs = [dict(player=r.player, stat=r.stat, line=float(r.line), key=r.key) for r in g.itertuples()]
        built = {False: build(reqs, day, None), True: build(reqs, day, rates)}
        if built[False] is None or built[True] is None:
            continue
        got = {flag: {(int(r["pid"]), r["key"], float(r["line"])): i for i, r in enumerate(b[1])} for flag, b in built.items()}
        for key in keys:
            sub = g[g["key"] == key]
            ids = [(int(r.player_id), key, float(r.line)) for r in sub.itertuples()]
            ok = [i for i, k in enumerate(ids) if k in got[False] and k in got[True]]
            if not ok:
                continue
            sub = sub.iloc[ok]
            ls = sub["line"].astype(float).tolist()
            out = sub[["game_date", "player_id", "stat", "result"]].copy()
            for name, (weighted, scale) in variants.items():
                X = built[weighted][0]
                xs = X.iloc[[got[weighted][ids[i]] for i in ok]].copy()
                xs[F.TEAM_LOAD] = xs[F.TEAM_LOAD].to_numpy() * scale
                out[name] = models[key].prob_over(xs, ls)[1]
            parts.append(out)
        print(f"{day}: done", flush=True)
    d = pd.concat(parts)
    d.to_csv(OUT / f"expected_presence_{cut}.csv", index=False)
    y = (d["result"] == "over").astype(float).to_numpy()
    nights = sorted(d["game_date"].unique())
    halves = [d["game_date"].isin(nights[: len(nights) // 2]).to_numpy(), d["game_date"].isin(nights[len(nights) // 2:]).to_numpy()]
    print(f"{len(d):,} lines over {len(nights)} nights, models trained before {cut}")
    print(f"{'inputs':16} Brier    vs as-now (95% range over nights)         vs shrink 0.75 (range)             first half  second half")
    sq = {n: (d[n].to_numpy() - y) ** 2 for n in variants}
    rng = np.random.default_rng(0)
    pick = [rng.integers(0, len(nights), len(nights)) for _ in range(1000)]
    by_night = {n: pd.Series(v).groupby(d["game_date"].to_numpy()).mean().reindex(nights).to_numpy() for n, v in sq.items()}
    for name in variants:
        cells = []
        for ref in ("as now", "as now x0.75"):
            diff = by_night[name] - by_night[ref]
            boots = [diff[p].mean() for p in pick]
            cells.append(f"{(sq[name] - sq[ref]).mean():+.5f} [{np.percentile(boots, 2.5):+.5f}, {np.percentile(boots, 97.5):+.5f}]")
        h = [float((sq[name] - sq["as now"])[m].mean()) for m in halves]
        print(f"{name:16} {sq[name].mean():.4f}   {cells[0]:34} {cells[1]:34} {h[0]:+.5f}   {h[1]:+.5f}", flush=True)
