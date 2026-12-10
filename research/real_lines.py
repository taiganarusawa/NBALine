"""What the graded PrizePicks lines in the app's own log say, run on the log as it stands (Nov 9 - Dec 8, 2026).

1. Honest forward calibration: each night's chance adjustment ("keep") is learned from the nights before it only, then scored on
   that night, against the model's raw chances and against always saying the base rate. (The app's own switch-on test works
   this way; the 56% headline in the README does not.) Plus how well the raw chances rank lines (AUC).
2. How lines moved: lines checked more than once before the game, how often and how far the number changed, and whether it
   moved toward the result.
3. Time before tip-off: how the raw chances do when a line was checked early in the day and when late.

Everything is read from data/prizepicks.db (the checks table); nothing is written to it, and PrizePicks isn't contacted.
    python -m research.harness launch real_lines research.jobs:real_lines"""
import numpy as np
import pandas as pd

from nbaline.paths import DATA
from nbaline.pickem import calibration as C
from nbaline.pickem.ingame import YES_NO
from nbaline.pickem.store import MORE_ONLY_TYPES, _last_seen, db

SCORING = {"Points", "Pts+Rebs+Asts", "Pts+Rebs", "Pts+Asts", "Fantasy Score"}   # stats that include points
BREAK_EVEN = 0.542                                                              # a 5- or 6-pick Flex, per pick


def load() -> pd.DataFrame:
    with db() as con:
        ck = pd.read_sql("SELECT * FROM checks", con)
    ck = ck[ck["result"].isin(["over", "under"]) & ck["p_over"].notna() & (ck["started"] == 0)
            & ~ck["line_type"].isin(MORE_ONLY_TYPES) & ~ck["stat"].isin(YES_NO)].copy()
    ck["y"] = (ck["result"] == "over").astype(float)
    ck["created"] = pd.to_datetime(ck["created_at"])
    return ck


def bootstrap_nights(per_night: pd.Series, draws: int = 4000, seed: int = 0) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    v = per_night.to_numpy()
    means = [v[rng.integers(0, len(v), len(v))].mean() for _ in range(draws)]
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def auc(p: np.ndarray, y: np.ndarray) -> float:
    ranks = pd.Series(p).rank().to_numpy()
    n1, n0 = y.sum(), (1 - y).sum()
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def forward_calibration(ck: pd.DataFrame):
    g = _last_seen(ck).copy()
    nights = sorted(g["game_date"].unique())
    rows, keeps = [], []
    for i, night in enumerate(nights):
        if i < C.MIN_FIT_NIGHTS:
            continue
        past, today = g[g["game_date"].isin(nights[:i])], g[g["game_date"] == night]
        keep = C.fit_keep(past["p_over"].to_numpy(), past["y"].to_numpy())
        keeps.append((night, keep))
        p_raw, y = today["p_over"].to_numpy(), today["y"].to_numpy()
        p_adj = C.adjust(p_raw, keep)
        base = past["y"].mean()
        rows.append(dict(night=night, n=len(today), raw=((p_raw - y) ** 2).mean(), adjusted=((p_adj - y) ** 2).mean(),
                         base=((base - y) ** 2).mean(), keep=keep))
    t = pd.DataFrame(rows)
    print(f"\n1. FORWARD CALIBRATION: {len(g):,} standard lines, {len(nights)} nights; scored on the {len(t)} nights after the first "
          f"{C.MIN_FIT_NIGHTS}, each with its adjustment learned from earlier nights only")
    w = t["n"] / t["n"].sum()
    for name in ("raw", "adjusted", "base"):
        print(f"   Brier {name:9} {(t[name] * w).sum():.4f}")
    for a, b, label in (("adjusted", "raw", "adjusted minus raw"), ("adjusted", "base", "adjusted minus always saying the base rate"),
                        ("raw", "base", "raw minus always saying the base rate")):
        d = t[a] - t[b]
        lo, hi = bootstrap_nights(d)
        print(f"   {label:46} {(d * w).sum():+.4f}  95% range over nights [{lo:+.4f}, {hi:+.4f}], lower on {(d < 0).sum()} of {len(d)} nights")
    print(f"   the keep each night learned: first {t['keep'].iloc[0]:.2f}, last {t['keep'].iloc[-1]:.2f}, "
          f"range {t['keep'].min():.2f} to {t['keep'].max():.2f}")
    # what the forward-adjusted chances say, by band, and the picks the app would have shown
    out = []
    for i, night in enumerate(nights):
        if i < C.MIN_FIT_NIGHTS:
            continue
        past = g[g["game_date"].isin(nights[:i])]
        keep = C.fit_keep(past["p_over"].to_numpy(), past["y"].to_numpy())
        today = g[g["game_date"] == night].copy()
        today["adj"] = C.adjust(today["p_over"], keep)
        out.append(today)
    f = pd.concat(out)
    side = np.where(f["adj"] >= 0.5, f["adj"], 1 - f["adj"])
    right = np.where(f["adj"] >= 0.5, f["y"] == 1, f["y"] == 0)
    shown = side >= BREAK_EVEN
    print(f"   picks the app would have shown ({BREAK_EVEN:.1%}+ for a side, adjustment learned from earlier nights only): "
          f"right {right[shown].mean():.1%} of {shown.sum():,} lines (break-even for a 5- or 6-pick Flex {BREAK_EVEN:.1%})")
    for name, mask in (("scoring stats", f["stat"].isin(SCORING).to_numpy()), ("non-scoring stats", ~f["stat"].isin(SCORING).to_numpy())):
        s = shown & mask
        print(f"      {name:18} right {right[s].mean():.1%} of {s.sum():,}")
    print("   forward-adjusted chance of More by band (said -> hit):")
    f["band"] = pd.cut(f["adj"], [0, .42, .46, .5, .54, .58, 1])
    print(f.groupby("band", observed=True).agg(n=("y", "size"), said=("adj", "mean"), hit=("y", "mean")).round(3).to_string())
    # does the raw chance rank lines at all?
    print("   how well the RAW chance ranks lines (AUC; 0.5 = no skill):")
    for name, mask in (("all", np.ones(len(g), bool)), ("scoring stats", g["stat"].isin(SCORING).to_numpy()),
                       ("non-scoring stats", ~g["stat"].isin(SCORING).to_numpy())):
        gg = g[mask]
        print(f"      {name:18} {auc(gg['p_over'].to_numpy(), gg['y'].to_numpy()):.3f} on {len(gg):,} lines")


def line_movement(ck: pd.DataFrame):
    k = ["game_date", "player_id", "stat"]
    std = ck[ck["line_type"].isna()].sort_values("created")
    first, last = std.groupby(k).first(), std.groupby(k).last()
    n = std.groupby(k).size()
    span = (last["created"] - first["created"]).dt.total_seconds() / 3600
    moved = first["line"] != last["line"]
    rep = n >= 2
    print(f"\n2. LINE MOVEMENT: {len(n):,} standard lines; {int(rep.sum()):,} were checked 2+ times before the game "
          f"(median {span[rep].median():.1f} hours between first and last check, 90th percentile {span[rep].quantile(.9):.1f})")
    print(f"   the number changed for {int((moved & rep).sum())} of them ({(moved & rep).sum() / rep.sum():.1%}); "
          f"for those checked 3+ hours apart: {int((moved & rep & (span >= 3)).sum())} of {int((rep & (span >= 3)).sum())} "
          f"({(moved & rep & (span >= 3)).sum() / max((rep & (span >= 3)).sum(), 1):.1%})")
    m = first[moved & rep].join(last[moved & rep][["line", "created"]], rsuffix="_last")
    if len(m) >= 20:
        move = m["line_last"] - m["line"]
        diff = m["actual"] - m["line"]
        print(f"   when it moved: average move {move.mean():+.2f} (average size {move.abs().mean():.2f}); "
              f"moved up {int((move > 0).sum())}, down {int((move < 0).sum())}")
        up, down = move > 0, move < 0
        print(f"   the stat finished above the FIRST line {(diff[up] > 0).mean():.1%} of the time when the line then moved up "
              f"(n={int(up.sum())}), and {(diff[down] > 0).mean():.1%} when it moved down (n={int(down.sum())}); "
              f"if lines move toward the truth, the first should be well above and the second well below 50%")
        err_first, err_last = (m["actual"] - m["line"]).abs().mean(), (m["actual"] - m["line_last"]).abs().mean()
        print(f"   average miss of the line: first {err_first:.2f}, last {err_last:.2f}")
        lean_more = m["p_over"] >= 0.5
        agree = ((move > 0) & lean_more) | ((move < 0) & ~lean_more)
        print(f"   model leaned More at the first check and the line then moved up, or leaned Less and it moved down: {int(agree.sum())} of {len(m)}")
    else:
        print(f"   only {len(m)} moved lines: too few to say how they moved")


def time_before_tip(ck: pd.DataFrame):
    sc = pd.read_csv(DATA / "schedule_2026-27.csv", dtype={"GAME_ID": str})
    sc["tip"] = pd.to_datetime(sc["TIPOFF_UTC"]).dt.tz_convert(None)
    d = ck.merge(sc[["GAME_ID", "tip"]], left_on="game_id", right_on="GAME_ID", how="inner")
    # created_at has no time zone: it is this computer's local time (Pacific, UTC-8 after Nov 1, 2026)
    d["created_utc"] = d["created"] + pd.Timedelta(hours=8)
    d["hours"] = (d["tip"] - d["created_utc"]).dt.total_seconds() / 3600
    bad = (d["hours"] < 0).mean()
    print(f"\n3. TIME BEFORE TIP-OFF: {len(d):,} graded pre-game checks (every check, not only the last); "
          f"{bad:.1%} would be after tip-off if created_at is Pacific time")
    d = d[d["hours"] >= 0].copy()
    d["when"] = pd.cut(d["hours"], [0, 1, 3, 6, 12, 40], labels=["under 1h", "1-3h", "3-6h", "6-12h", "12h+"])
    r = d.groupby("when", observed=True).apply(lambda g: pd.Series(dict(
        n=len(g), nights=g["game_date"].nunique(), said=g["p_over"].mean(), hit=g["y"].mean(),
        brier=((g["p_over"] - g["y"]) ** 2).mean(), base=((g["y"].mean() - g["y"]) ** 2).mean(),
        auc=auc(g["p_over"].to_numpy(), g["y"].to_numpy()) if g["y"].nunique() == 2 else np.nan)), include_groups=False)
    r["brier_minus_base"] = r["brier"] - r["base"]
    print("   raw chances (before the app's adjustment), by how long before tip-off the line was checked:")
    print(r.round(4).to_string())
    return d


def run():
    ck = load()
    print(f"{len(ck):,} graded pre-game standard check rows, {ck['game_date'].nunique()} nights ({ck['game_date'].min()} to {ck['game_date'].max()})")
    forward_calibration(ck)
    line_movement(ck)
    time_before_tip(ck)
