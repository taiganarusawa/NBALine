"""Rotation players who sat without being flagged out: how often, and can they be seen coming before tip-off?

For every team-night in the saved injury reports (Dec 25, 2025 to Apr 12, 2026, and Oct 20 to Dec 8, 2026) the report used is the latest one saved
at least 30 minutes before tip-off (never a later one, which could already know who was scratched). A rotation player (usual minutes 15+ over his
previous 10 games, on the team in the last 10 days) who is not listed Out or Doubtful on that report is "expected to play". If he then doesn't play
he's an unexpected sit, either listed (Questionable, Probable, Available) or not on the report at all. Team-nights where the team hadn't submitted
its list yet, or that have no report at least 30 minutes before tip-off, are left out.

Then: how often it happens, whether it clusters by things known before the game (back-to-back, minutes last game, games in a row, recent misses, late
in the season, how many teammates are already out), and whether those predict it (a plain logistic regression, 5-fold by date, AUC; 0.5 = nothing
to see). Exploratory: no model is added to the app.
    python -m research.harness launch unreported research.jobs:unreported_absences"""
import json
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from nbaline import injuries as I
from nbaline.paths import DATA, EXPERIMENTS, INJURY_REPORTS
from nbaline.predictor import norm

OUT = EXPERIMENTS / "research"
ROTATION_MIN = 15
MIN_BEFORE_TIP = 30   # minutes: the report used must have been saved at least this long before tip-off


def parse_tip(game_time: str) -> tuple[int, int] | None:
    """'07:30 (ET)' -> (19, 30). Reports drop AM/PM; NBA tip-offs are never before noon."""
    try:
        hh, mm = game_time.split(" ")[0].split(":")
        hh, mm = int(hh), int(mm)
    except ValueError:
        return None
    return (hh if hh >= 12 else hh + 12, mm)


def load_team_nights() -> dict:
    """{(date, team code): dict(tip=datetime, reports=[(time, {player key: status})], ...)} from every saved daily file."""
    codes = I.team_codes()
    nights: dict = {}
    for f in sorted(INJURY_REPORTS.glob("*.json")):
        day = pd.Timestamp(f.stem)
        reports = json.loads(f.read_text(encoding="utf-8"))["reports"]
        gd = day.strftime("%m/%d/%Y")
        for hhmm, rep in sorted(reports.items()):
            t = datetime.combine(day.date(), datetime.strptime(hhmm, "%H:%M").time())
            not_sub = {(m, c) for d, m, c in rep["not_submitted"] if d in (gd, "*")}
            per_team: dict = {}
            for p in rep["players"]:
                if p["game_date"] != gd:
                    continue
                code = I.to_code(p["team"], codes)
                if code is None:
                    continue
                per_team.setdefault(code, dict(matchup=p["matchup"], tip=parse_tip(p["game_time"]), flagged={}))["flagged"][norm(p["player"])] = p["status"]
            for code, info in per_team.items():
                n = nights.setdefault((day, code), dict(matchup=info["matchup"], tip=info["tip"], reports=[]))
                n["reports"].append((t, info["flagged"], (info["matchup"], code) in not_sub))
    return nights


def build() -> pd.DataFrame:
    nights = load_team_nights()
    pl = pd.read_csv(DATA / "player_logs.csv", usecols=["PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION", "GAME_DATE", "MIN"])
    pl["GAME_DATE"] = pd.to_datetime(pl["GAME_DATE"])
    pl["MIN"] = pd.to_numeric(pl["MIN"], errors="coerce").fillna(0)
    pl["key"] = pl["PLAYER_NAME"].map(norm)
    pl = pl.sort_values(["PLAYER_ID", "GAME_DATE"])
    by_player = {pid: g.reset_index(drop=True) for pid, g in pl.groupby("PLAYER_ID")}
    team_games = pl.groupby("TEAM_ABBREVIATION")["GAME_DATE"].apply(lambda s: np.sort(s.unique()))
    rows, skipped = [], dict(no_tip=0, no_report=0, not_submitted=0, no_game=0)
    for (day, team), n in sorted(nights.items()):
        if team not in team_games.index or day not in set(team_games[team]):
            skipped["no_game"] += 1      # a listed team that didn't play that night (report lists later games too)
            continue
        if n["tip"] is None:
            skipped["no_tip"] += 1
            continue
        tip = datetime.combine(day.date(), datetime.min.time()) + timedelta(hours=n["tip"][0], minutes=n["tip"][1])
        usable = [r for r in n["reports"] if r[0] <= tip - timedelta(minutes=MIN_BEFORE_TIP)]
        if not usable:
            skipped["no_report"] += 1
            continue
        rt, flagged, pending = usable[-1]
        if pending:
            skipped["not_submitted"] += 1
            continue
        tg = team_games[team]
        prior = tg[tg < day.to_datetime64()]
        b2b = bool(len(prior) and (day - pd.Timestamp(prior[-1])).days == 1)
        team_out = sum(s in ("Out", "Doubtful") for s in flagged.values())
        recent = pl[(pl["TEAM_ABBREVIATION"] == team) & (pl["GAME_DATE"] < day) & (pl["GAME_DATE"] >= day - pd.Timedelta(days=10))]
        for pid in recent["PLAYER_ID"].unique():
            g = by_player[pid]
            before = g[g["GAME_DATE"] < day]
            last10 = before.tail(10)
            if len(last10) < 3 or last10["MIN"].mean() < ROTATION_MIN:
                continue
            key = g["key"].iloc[-1]
            status = flagged.get(key)
            if status in ("Out", "Doubtful"):
                continue                       # flagged out: not an unexpected sit whatever happens
            played = bool(((g["GAME_DATE"] == day) & (g["MIN"] > 0)).any())
            team_before = list(prior[-10:])
            missed10 = sum(1 for d in team_before if not ((g["GAME_DATE"] == pd.Timestamp(d)) & (g["MIN"] > 0)).any())
            streak = 0
            for d in reversed(team_before):
                if ((g["GAME_DATE"] == pd.Timestamp(d)) & (g["MIN"] > 0)).any():
                    streak += 1
                else:
                    break
            week = [d for d in prior if pd.Timestamp(d) >= day - pd.Timedelta(days=7)]
            rows.append(dict(date=day, team=team, player=g["PLAYER_NAME"].iloc[-1], played=played, listed=status or "not listed",
                             usual_min=float(last10["MIN"].mean()), min_last=float(before["MIN"].iloc[-1]) if len(before) else np.nan,
                             b2b=b2b, team_games_7d=len(week), streak=streak, missed10=missed10, team_out=team_out,
                             days_since_game=(day - before["GAME_DATE"].iloc[-1]).days if len(before) else np.nan,
                             month=day.month, report_time=rt.strftime("%H:%M"), tip=n["tip"][0] + n["tip"][1] / 60))
    print(f"team-nights skipped: {skipped}", flush=True)
    return pd.DataFrame(rows)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def run():
    d = build()
    d.to_csv(OUT / "unreported_absences_rows.csv", index=False)
    d["sat"] = ~d["played"]
    d["unlisted_sit"] = d["sat"] & (d["listed"] == "not listed")
    n, k = len(d), int(d["sat"].sum())
    print(f"{n:,} rotation player-games not flagged Out or Doubtful, on {d[['date', 'team']].drop_duplicates().shape[0]:,} team-nights "
          f"({d['date'].nunique()} days)", flush=True)
    print(f"   sat anyway: {k:,} ({k / n:.2%}); of them listed {d[d['sat']]['listed'].value_counts().to_dict()}", flush=True)
    base = d["unlisted_sit"].mean()
    print(f"   sat and were NOT on the report: {int(d['unlisted_sit'].sum()):,} ({base:.2%} of rotation players expected to play; "
          f"about {base * 10:.2f} per team-night with a 10-man rotation)", flush=True)
    # how often by listing: the chance a listed-but-not-out player sits
    print("\nchance of sitting by what the report said (rotation players not flagged out):")
    for status, g in d.groupby("listed"):
        lo, hi = wilson(int(g["sat"].sum()), len(g))
        print(f"   {status:14} n={len(g):6,}  sat {g['sat'].mean():6.1%}  [{lo:.1%}, {hi:.1%}]")
    # who sits without being listed: what was known before the game
    u = d[d["listed"] == "not listed"].copy()      # not listed at all: sitting here is the surprise
    print(f"\nAMONG ROTATION PLAYERS NOT ON THE REPORT ({len(u):,} player-games, {int(u['sat'].sum())} sat):")
    bins = {
        "back-to-back (team played yesterday)": u["b2b"],
        "minutes last game 36+": u["min_last"] >= 36,
        "minutes last game under 15": u["min_last"] < 15,
        "played all of the team's last 10 games": u["missed10"] == 0,
        "missed 1-2 of the team's last 10": u["missed10"].between(1, 2),
        "missed 3+ of the team's last 10": u["missed10"] >= 3,
        "4+ team games in the last 7 days": u["team_games_7d"] >= 4,
        "3+ teammates already flagged out": u["team_out"] >= 3,
        "0-1 teammates flagged out": u["team_out"] <= 1,
        "usual minutes 30+": u["usual_min"] >= 30,
        "usual minutes 15-22": u["usual_min"] < 22,
        "March-April": u["month"].isin([3, 4]),
        "Oct-Dec": u["month"].isin([10, 11, 12]),
        "Jan-Feb": u["month"].isin([1, 2]),
    }
    print(f"   all {len(u):,}: sat {u['sat'].mean():.2%}")
    for name, mask in bins.items():
        g = u[mask.to_numpy()]
        lo, hi = wilson(int(g["sat"].sum()), len(g))
        print(f"   {name:42} n={len(g):6,}  sat {g['sat'].mean():6.2%}  [{lo:.2%}, {hi:.2%}]   sits: {int(g['sat'].sum())}")
    # can the pre-game facts predict it at all?
    try:
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import roc_auc_score
        from sklearn.model_selection import GroupKFold
        X = pd.DataFrame({"b2b": u["b2b"].astype(float), "min_last": u["min_last"].fillna(u["usual_min"]), "usual_min": u["usual_min"],
                          "missed10": u["missed10"], "streak": u["streak"].clip(upper=10), "team_games_7d": u["team_games_7d"],
                          "team_out": u["team_out"], "late_season": u["month"].isin([3, 4]).astype(float)})
        X = (X - X.mean()) / X.std()
        y = u["sat"].astype(int).to_numpy()
        pred = np.zeros(len(u))
        for tr, te in GroupKFold(5).split(X, y, groups=u["date"].dt.strftime("%Y-%m-%d")):
            pred[te] = LogisticRegression(max_iter=1000, C=0.5).fit(X.iloc[tr], y[tr]).predict_proba(X.iloc[te])[:, 1]
        auc = roc_auc_score(y, pred)
        rng = np.random.default_rng(0)
        boots = []
        for _ in range(300):
            ix = rng.integers(0, len(y), len(y))
            if y[ix].min() != y[ix].max():
                boots.append(roc_auc_score(y[ix], pred[ix]))
        print(f"\nCAN WHAT'S KNOWN BEFORE THE GAME PREDICT WHO SITS (not on the report)? AUC {auc:.3f} (95% range {np.percentile(boots, 2.5):.3f} to "
              f"{np.percentile(boots, 97.5):.3f}; 0.5 = nothing), {int(y.sum())} sits among {len(y):,}, 5-fold by date", flush=True)
        coef = pd.Series(LogisticRegression(max_iter=1000, C=0.5).fit(X, y).coef_[0], index=X.columns).sort_values()
        print("   standardized weights (positive = more likely to sit):", {k: round(float(v), 2) for k, v in coef.items()})
    except Exception as e:  # keep the descriptive tables even if the model fails
        print("model step failed:", type(e).__name__, e)
    print("\nthe players behind the sits, by team (count of unreported sits):")
    print(u[u["sat"]].groupby("team").size().sort_values(ascending=False).head(8).to_dict())
