"""What changes on the PrizePicks board between two of your pastes or checks of the same game day, from the app's own log.

Read-only on data/prizepicks.db (the checks table); PrizePicks isn't contacted. A snapshot is every line logged in the same minute; only board-sized
ones (100+ lines) are used, and two consecutive snapshots of a game day count as comparable when 70%+ of the players on the smaller one are on both.
For each pair: how many kept lines changed their number, how many lines disappeared or appeared, and, the point of it, whether a player who left the board
BEFORE his game's tip-off then didn't play (a void result, or no stat) more often than one who stayed. Lines that vanish because the game started are not counted.
    python -m research.harness launch board_changes research.jobs:board_changes"""
import pandas as pd

from nbaline.paths import DATA
from nbaline.pickem.store import db


def run():
    with db() as con:
        ck = pd.read_sql("SELECT * FROM checks WHERE started = 0", con)
    sc = pd.read_csv(DATA / "schedule_2026-27.csv", dtype={"GAME_ID": str})
    tip = sc.assign(tip=pd.to_datetime(sc["TIPOFF_UTC"]).dt.tz_convert(None)).set_index("GAME_ID")["tip"]
    ck["snap"] = pd.to_datetime(ck["created_at"]).dt.floor("min")           # this computer's local time, Pacific (UTC-8 after Nov 1)
    ck["tip"] = ck["game_id"].map(tip)
    ck["type"] = ck["line_type"].fillna("standard")
    last = ck.sort_values("snap").groupby(["game_date", "player_id"]).last()
    did_not_play = last["result"].eq("void") | (last["actual"].isna() & last["result"].isna())
    pairs, left, stayed = [], [], []
    for day, g in ck.groupby("game_date"):
        snaps = g.groupby("snap").size()
        snaps = snaps[snaps >= 100].index.sort_values()
        for a, b in zip(snaps[:-1], snaps[1:]):
            A, B = g[g["snap"] == a], g[g["snap"] == b]
            pa, pb = set(A["player_id"]), set(B["player_id"])
            if len(pa & pb) / max(min(len(pa), len(pb)), 1) < 0.7:
                continue
            ka = {(r.player_id, r.stat, r.type): r.line for r in A.itertuples()}
            kb = {(r.player_id, r.stat, r.type): r.line for r in B.itertuples()}
            both = set(ka) & set(kb)
            tips = A.drop_duplicates("player_id").set_index("player_id")["tip"]
            b_utc = b + pd.Timedelta(hours=8)
            before_tip = {p for p in pa - pb if pd.notna(tips.get(p)) and tips[p] > b_utc + pd.Timedelta(minutes=5)}
            left += [(day, p) for p in before_tip]
            stayed += [(day, p) for p in pa & pb]
            pairs.append(dict(gap_h=(b - a).total_seconds() / 3600, lines=len(ka), kept=len(both), changed=sum(ka[k] != kb[k] for k in both),
                              new_for_player_on_board=sum(1 for k in set(kb) - set(ka) if k[0] in pa), new_players=len(pb - pa),
                              left_before_tip=len(before_tip), left_after_start=len((pa - pb) - before_tip)))
    r = pd.DataFrame(pairs)
    print(f"{len(r)} comparable pairs of board snapshots on {ck['game_date'].nunique()} game days; median gap {r['gap_h'].median():.1f} hours")
    print(f"kept lines that changed their number: {r['changed'].sum()} of {r['kept'].sum():,} ({r['changed'].sum() / r['kept'].sum():.2%}); "
          f"new lines for players already on the board: {r['new_for_player_on_board'].sum():,}; new players: {r['new_players'].sum()}")
    print(f"players who left the board before their game's tip-off: {r['left_before_tip'].sum()}; after the game started: {r['left_after_start'].sum()}")
    for name, keys in (("left the board before tip-off", left), ("stayed on the board", stayed)):
        idx = [k for k in set(keys) if k in did_not_play.index]
        s = did_not_play.loc[idx]
        print(f"   {name:32} {len(idx):5} players, did not play {s.mean():.1%} ({int(s.sum())})")
