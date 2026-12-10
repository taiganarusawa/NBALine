"""How often players on the official injury report actually play, by tag, reason and how big a part of the rotation they are.

Reads every day saved in data/injury_reports (the daily files the app keeps, plus the back-filled 2025-26 ones) and the box
scores. Names are matched with accents and punctuation stripped (predictor.norm): comparing them exactly counted players like
Jokic, Porzingis and Nurkic as "did not play" (302 of 5,656 rows in the first version of this analysis, run on 2026-12-09).

    python -m research.harness launch injury_reliability research.jobs:injury_reliability

Writes experiments/research/injury_reliability.csv (by tag) and injury_reliability_rows.csv (one row per player and game day)."""
import json

import numpy as np
import pandas as pd

from nbaline.paths import DATA, EXPERIMENTS, INJURY_REPORTS
from nbaline.predictor import norm

OUT = EXPERIMENTS / "research"
ROTATION_MIN = 15
EARLY, LATE = "11:00", "19:00"   # the back-filled and live reports usually include these two times


def load_reports() -> pd.DataFrame:
    """One row per player and game day: his tag on the day's first report, at 17:00, and on its last."""
    rows = []
    for f in sorted(INJURY_REPORTS.glob("*.json")):
        day = json.loads(f.read_text(encoding="utf-8"))["reports"]
        times = sorted(day)
        seen = {}
        for t in times:
            for p in day[t]["players"]:
                key = (p["game_date"], p["player"], p["team"])
                seen.setdefault(key, {})[t] = (p["status"], p["reason"])
        for (gdate, player, team), by_time in seen.items():
            first_t, last_t = min(by_time), max(by_time)
            mid = by_time.get("17:00") or by_time.get("15:00")
            rows.append(dict(date=pd.to_datetime(gdate), player=player, team=team, status=by_time[last_t][0],
                             reason=by_time[last_t][1], first=by_time[first_t][0], first_time=first_t, last_time=last_t,
                             mid=mid[0] if mid else None, n_reports=len(by_time), source_file=f.name))
    rep = pd.DataFrame(rows)
    # a game-day row can appear in several daily files (a report lists tomorrow's games too): keep the one from the day itself
    rep = rep[rep["source_file"].str[:10] == rep["date"].dt.strftime("%Y-%m-%d")].drop(columns="source_file")
    return rep.drop_duplicates(["date", "player", "team"], keep="last")


def outcomes(rep: pd.DataFrame) -> pd.DataFrame:
    """Add whether he played and his usual minutes (his previous 10 games, at least 3), matching names accent-free."""
    pl = pd.read_csv(DATA / "player_logs.csv", usecols=["PLAYER_ID", "PLAYER_NAME", "GAME_DATE", "MIN"])
    pl["GAME_DATE"] = pd.to_datetime(pl["GAME_DATE"])
    pl["MIN"] = pd.to_numeric(pl["MIN"], errors="coerce")
    pl["key"] = pl["PLAYER_NAME"].map(norm)
    ids = pl.drop_duplicates("key", keep="last").set_index("key")["PLAYER_ID"]
    rep = rep.assign(key=rep["player"].map(norm))
    rep["PID"] = rep["key"].map(ids)
    covered = pl["GAME_DATE"].max()
    rep = rep[rep["date"] <= covered].copy()
    played = pl.loc[pl["MIN"].fillna(0) > 0, ["PLAYER_ID", "GAME_DATE", "MIN"]].rename(columns={"GAME_DATE": "date", "MIN": "min_played"})
    rep = rep.merge(played, left_on=["PID", "date"], right_on=["PLAYER_ID", "date"], how="left")
    rep["played"] = rep["min_played"].fillna(0) > 0
    by_player = {pid: g.sort_values("GAME_DATE") for pid, g in pl.groupby("PLAYER_ID")}
    usual = []
    for r in rep.itertuples():
        g = by_player.get(r.PID)
        before = g[g["GAME_DATE"] < r.date].tail(10)["MIN"] if g is not None and not pd.isna(r.PID) else None
        usual.append(float(before.mean()) if before is not None and before.notna().sum() >= 3 else np.nan)
    rep["usual_min"] = usual
    rep["known_player"] = rep["PID"].notna()
    rep["rotation"] = rep["usual_min"] >= ROTATION_MIN
    return rep


def summarize(rep: pd.DataFrame) -> pd.DataFrame:
    out = []
    for (status, rot), g in rep.groupby(["status", "rotation"]):
        ratio = (g[g["played"]]["min_played"] / g[g["played"]]["usual_min"]).mean() if g["played"].sum() else np.nan
        out.append(dict(status=status, rotation=bool(rot), n=len(g), played=round(g["played"].mean(), 3),
                        se=round(float(np.sqrt(g["played"].mean() * (1 - g["played"].mean()) / len(g))), 3),
                        minutes_vs_usual=round(float(ratio), 2) if ratio == ratio else None))
    return pd.DataFrame(out)


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    rep = outcomes(load_reports())
    print(f"{len(rep):,} player-game rows, {rep['date'].nunique()} game days ({rep['date'].min().date()} to {rep['date'].max().date()}); "
          f"{(~rep['known_player']).sum()} rows are players with no NBA game in the logs (rookies, two-way, G League)", flush=True)
    rep.to_csv(OUT / "injury_reliability_rows.csv", index=False)
    table = summarize(rep)
    table.to_csv(OUT / "injury_reliability.csv", index=False)
    print(table.to_string(index=False), flush=True)
    rot = rep[rep["rotation"]]
    for label, mask in (("Questionable", rot["status"] == "Questionable"), ("Probable", rot["status"] == "Probable")):
        q = rot[mask]
        print(f"\n{label} rotation players by reason (n >= 15):")
        t = q.groupby(q["reason"].str.split(" - ").str[0].str.slice(0, 30)).agg(n=("played", "size"), played=("played", "mean"))
        print(t[t["n"] >= 15].sort_values("n", ascending=False).round(2).to_string())
    print("\nplayed share by the tag on the day's FIRST report -> LAST report (rotation players):")
    t = rot.groupby(["first", "status"]).agg(n=("played", "size"), played=("played", "mean"))
    print(t[t["n"] >= 15].round(2).to_string())
    print("\nQuestionable rotation players by the tag at 17:00 (when present) vs the last report:")
    qq = rot[rot["mid"] == "Questionable"]
    print(f"  Questionable at 17:00: n={len(qq)}, played {qq['played'].mean():.1%}; of them still Questionable at the last report: "
          f"{(qq['status'] == 'Questionable').mean():.0%} (played {qq[qq['status'] == 'Questionable']['played'].mean():.1%}), "
          f"changed to Out/Doubtful: {qq['status'].isin(['Out', 'Doubtful']).mean():.0%}, to Probable/Available: "
          f"{qq['status'].isin(['Probable', 'Available']).mean():.0%}")
