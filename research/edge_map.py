"""Where does the model's edge on real PrizePicks lines live? By stat, player role, usual minutes and confidence.

Diagnostic only: nothing here becomes another calibration adjustment. The adjusted chance is the app's shrink learned forward (each night
from earlier nights only, research/real_lines.py). For every group of lines: how many, how well the raw chance ranks them (AUC), whether
the adjusted chance beats always saying the base rate (Brier, 95% range resampling whole nights), and how the picks the app would have
shown (54.2%+ for a side) did against the 54.2% a 5- or 6-pick Flex needs. With this many groups some will look good by luck, so the
shown-picks tests are corrected with Benjamini-Hochberg (a 10% false discovery rate) and a group is only called a finding if it survives.

Role, usual minutes and recent absence come from each player's features as they stood before that game (the cached training rows,
whose inputs use only earlier games and tonight's posted role).
    python -m research.harness launch edge_map research.jobs:edge_map"""
import numpy as np
import pandas as pd
from scipy.stats import norm

from nbaline import features as F
from nbaline.paths import EXPERIMENTS
from nbaline.pickem import calibration as C
from nbaline.pickem.store import _last_seen
from research import real_lines as RL

OUT = EXPERIMENTS / "research"


def forward_table(ck: pd.DataFrame) -> pd.DataFrame:
    """One row per graded standard line with its forward-adjusted chance and the base rate known before that night."""
    g = _last_seen(ck).copy()
    nights = sorted(g["game_date"].unique())
    parts = []
    for i, night in enumerate(nights):
        if i < C.MIN_FIT_NIGHTS:
            continue
        past = g[g["game_date"].isin(nights[:i])]
        keep = C.fit_keep(past["p_over"].to_numpy(), past["y"].to_numpy())
        today = g[g["game_date"] == night].copy()
        today["adj"] = C.adjust(today["p_over"], keep)
        today["base"] = past["y"].mean()
        parts.append(today)
    f = pd.concat(parts)
    f["side_more"] = f["adj"] >= 0.5
    f["side_p"] = np.where(f["side_more"], f["adj"], 1 - f["adj"])
    f["right"] = np.where(f["side_more"], f["y"] == 1, f["y"] == 0)
    f["shown"] = f["side_p"] >= RL.BREAK_EVEN
    f["scoring"] = f["stat"].isin(RL.SCORING)
    return f


def add_roles(f: pd.DataFrame) -> pd.DataFrame:
    """Usual minutes and role before each game, from the cached features."""
    df = F.load_features()
    df = df.sort_values(["PLAYER_ID", "GAME_DATE"])
    prev_team = df.groupby("PLAYER_ID")["TEAM_ID"].shift(1)
    new = (df["TEAM_ID"] != prev_team) & prev_team.notna()
    df["_run"] = new.groupby(df["PLAYER_ID"]).cumsum()
    df["games_with_team"] = df.groupby(["PLAYER_ID", "_run"]).cumcount()   # games already played for the current team
    df["had_other_team"] = df["_run"] > 0
    cols = ["PLAYER_ID", "GAME_DATE", "MIN_EWM", "MIN_L10", "MIN_STD_L10", "START_RATE_L10", "STARTING", "GAMES_SINCE_RETURN", "games_with_team", "had_other_team"]
    d = df[cols].copy()
    d["game_date"] = d["GAME_DATE"].dt.strftime("%Y-%m-%d")
    del df
    m = f.merge(d.drop(columns="GAME_DATE"), left_on=["player_id", "game_date"], right_on=["PLAYER_ID", "game_date"], how="left")
    usual, starting, rate = m["MIN_EWM"], m["STARTING"] == 1, m["START_RATE_L10"]
    role = np.select(
        [usual < 15, m["GAMES_SINCE_RETURN"].between(0, 5), m["had_other_team"] & (m["games_with_team"] <= 5),
         starting & (rate < 0.5), starting, ~starting & (rate >= 0.5)],
        ["low minutes (<15 a game)", "just back from an absence", "new team (first 5 games)", "starting in place of a usual reserve",
         "established starter", "usual starter, off the bench tonight"], default="bench regular")
    m["role"] = np.where(usual.isna(), "unknown", role)
    m["min_cv"] = m["MIN_STD_L10"] / m["MIN_L10"].where(m["MIN_L10"] > 0)   # how much his minutes swing, over his previous 10 games
    m["minutes"] = pd.cut(usual, [0, 15, 20, 25, 30, 35, 60], labels=["<15", "15-20", "20-25", "25-30", "30-35", "35+"], right=False)
    m["confidence"] = pd.cut(m["side_p"], [0.5, 0.52, 0.54, 0.56, 1.0], labels=["50-52%", "52-54%", "54-56%", "56%+"], right=False)
    return m


def summarize(m: pd.DataFrame, by, min_lines: int = 150) -> pd.DataFrame:
    rows = []
    for key, g in m.groupby(by, observed=True):
        if len(g) < min_lines:
            continue
        sh = g[g["shown"]]
        brier_gain = ((g["base"] - g["y"]) ** 2) - ((g["adj"] - g["y"]) ** 2)      # positive = the adjusted chance beat the base rate
        per_night = brier_gain.groupby(g["game_date"]).mean()
        lo, hi = RL.bootstrap_nights(per_night) if len(per_night) >= 5 else (np.nan, np.nan)
        n_sh, right = len(sh), sh["right"].mean() if len(sh) else np.nan
        z = (right - RL.BREAK_EVEN) / np.sqrt(RL.BREAK_EVEN * (1 - RL.BREAK_EVEN) / n_sh) if n_sh >= 30 else np.nan
        rows.append(dict(group=" | ".join(map(str, key)) if isinstance(key, tuple) else str(key), lines=len(g), nights=g["game_date"].nunique(),
                         auc=RL.auc(g["p_over"].to_numpy(), g["y"].to_numpy()) if g["y"].nunique() == 2 else np.nan,
                         brier_gain_vs_base=float(brier_gain.mean()), gain_lo=lo, gain_hi=hi,
                         shown=n_sh, shown_right=right, p_vs_break_even=1 - norm.cdf(z) if z == z else np.nan))
    return pd.DataFrame(rows)


def benjamini_hochberg(p: pd.Series, q: float = 0.10) -> pd.Series:
    """Which of these p-values survive a q false discovery rate."""
    ok = p.notna()
    ranked = p[ok].sort_values()
    m = len(ranked)
    passes = (ranked.to_numpy() <= q * np.arange(1, m + 1) / m)
    cutoff = ranked.to_numpy()[passes.nonzero()[0].max()] if passes.any() else -1
    return (p <= cutoff) & ok


def run():
    ck = RL.load()
    f = forward_table(ck)
    print(f"{len(f):,} graded standard lines on {f['game_date'].nunique()} nights scored forward; "
          f"{int(f['shown'].sum()):,} would have been shown (54.2%+ for a side), right {f.loc[f['shown'], 'right'].mean():.1%}", flush=True)
    m = add_roles(f)
    tables = {}
    for name, by in (("stat", "stat"), ("role", "role"), ("minutes", "minutes"), ("confidence", "confidence"),
                     ("side", "side_more"), ("scoring_x_role", ["scoring", "role"]), ("scoring_x_minutes", ["scoring", "minutes"]),
                     ("stat_x_side", ["stat", "side_more"])):
        t = summarize(m, by, min_lines=150 if "x" not in name else 120)
        t.insert(0, "cut", name)
        tables[name] = t
    allt = pd.concat(tables.values(), ignore_index=True)
    allt["survives_fdr"] = benjamini_hochberg(allt["p_vs_break_even"])
    allt.to_csv(OUT / "edge_map.csv", index=False)
    show = lambda t: t.drop(columns=["cut", "survives_fdr"]).round(4).to_string(index=False)
    for name in ("stat", "role", "minutes", "confidence", "side", "scoring_x_role", "scoring_x_minutes"):
        print(f"\nBY {name.upper().replace('_', ' ')}:")
        t = tables[name].merge(allt[["cut", "group", "survives_fdr"]], on=["cut", "group"], how="left")
        t["fdr"] = np.where(t["survives_fdr"], "YES", "")
        print(t.sort_values("brier_gain_vs_base", ascending=False).drop(columns=["cut", "survives_fdr"]).round(4).to_string(index=False), flush=True)
    sig = allt[allt["survives_fdr"]]
    print(f"\n{len(allt)} group tests; {len(sig)} survive a 10% false discovery rate (shown picks right more often than 54.2%):")
    if len(sig):
        print(sig[["cut", "group", "shown", "shown_right", "p_vs_break_even"]].round(4).to_string(index=False))
    # which probability updates are informative: same line, checked early (3h+ before tip) and late (under 1h)
    updates()


def updates():
    ck = RL.load()
    sc = pd.read_csv(RL.DATA / "schedule_2026-27.csv", dtype={"GAME_ID": str})
    sc["tip"] = pd.to_datetime(sc["TIPOFF_UTC"]).dt.tz_convert(None)
    d = ck.merge(sc[["GAME_ID", "tip"]], left_on="game_id", right_on="GAME_ID")
    d["hours"] = (d["tip"] - (d["created"] + pd.Timedelta(hours=8))).dt.total_seconds() / 3600
    d = d[d["hours"] >= 0]
    key = ["game_date", "player_id", "stat", "line"]
    early = d[d["hours"] >= 3].sort_values("created").groupby(key).first()
    late = d[d["hours"] < 1].sort_values("created").groupby(key).last()
    b = early.join(late, lsuffix="_e", rsuffix="_l", how="inner")
    delta, resid = b["p_over_l"] - b["p_over_e"], b["y_e"] - b["p_over_e"]
    print(f"\nWHICH UPDATES HELP ({len(b):,} lines checked both 3h+ and under 1h before tip, {b.reset_index()['game_date'].nunique()} nights):")
    slope = float((delta * resid).sum() / (delta ** 2).sum())
    nights = delta.index.get_level_values("game_date")
    sums = pd.DataFrame({"dr": delta * resid, "dd": delta ** 2}).groupby(nights).sum()          # per night: sum of d*r and of d*d
    rng = np.random.default_rng(0)
    pick = rng.integers(0, len(sums), (4000, len(sums)))
    boots = sums["dr"].to_numpy()[pick].sum(axis=1) / sums["dd"].to_numpy()[pick].sum(axis=1)  # pooled slope, nights resampled
    lo, hi = np.percentile(boots, [2.5, 97.5])
    print(f"   if an update carries information, the outcome should lean the way the chance moved; slope of (result minus early chance) on the "
          f"change = {slope:+.2f} (1.0 would be a fully informative update, 0 none), 95% range over nights [{lo:+.2f}, {hi:+.2f}]")
    for name, mask in (("moved up 3+ points", delta >= 0.03), ("moved down 3+ points", delta <= -0.03), ("moved less than 3 points", delta.abs() < 0.03)):
        x = b[mask.to_numpy()]
        print(f"   {name:26} n={len(x):4}  early chance {x['p_over_e'].mean():.3f}  late chance {x['p_over_l'].mean():.3f}  went over {x['y_e'].mean():.3f}")


# The three hypotheses the first look at 25 nights (Nov 10 - Dec 8, 2026) suggested. Written down on 2026-12-09, before any later
# night was scored, so they can be tested once on lines from after that date and not adjusted afterwards.
PREREGISTERED = {
    "H1 non-scoring stats, usual minutes 25-35": lambda m: (~m["scoring"]) & m["minutes"].isin(["25-30", "30-35"]),
    "H2 dunks, blocks, fouls, offensive and defensive rebounds": lambda m: m["stat"].isin(
        ["Dunks", "Blocked Shots", "Personal Fouls", "Offensive Rebounds", "Defensive Rebounds"]),
    "H3 scoring stats (Points and the combos with points)": lambda m: m["scoring"],
}
MIN_SHOWN = {"H1": 500, "H2": 150, "H3": 500}


def preregistered(since: str = "2026-12-09"):
    """Shown picks (54.2%+ for a side, adjustment learned forward) on nights from `since` on, against the 54.2% a 5- or 6-pick Flex needs.
    H1 and H2 predict a rate above it, H3 predicts none. Each is only judged with enough shown picks (MIN_SHOWN)."""
    ck = RL.load()
    f = forward_table(ck)
    m = add_roles(f[f["game_date"] >= since])
    print(f"nights from {since}: {m['game_date'].nunique()}, lines {len(m):,}, shown {int(m['shown'].sum()):,}")
    for name, rule in PREREGISTERED.items():
        sh = m[rule(m) & m["shown"]]
        need = MIN_SHOWN[name[:2]]
        if len(sh) == 0:
            print(f"   {name}: no shown picks yet")
            continue
        right, n = sh["right"].mean(), len(sh)
        se = np.sqrt(RL.BREAK_EVEN * (1 - RL.BREAK_EVEN) / n)
        print(f"   {name}: right {right:.1%} of {n:,} shown picks ({(right - RL.BREAK_EVEN) / se:+.1f} standard errors from {RL.BREAK_EVEN:.1%})"
              f"{'' if n >= need else f'; too few to judge, needs {need}'}")
    # H4 (exploratory, registered 2026-12-10 after the discovery nights): inside non-scoring stats at 25-35 usual minutes, steady players (minutes
    # swing below CV_CUTS[0]) and swingy ones (above CV_CUTS[1]) do about equally well. A difference of more than 5 points would count against it.
    band = m[(~m["scoring"]) & m["minutes"].isin(["25-30", "30-35"]) & m["shown"]]
    steady, swingy = band[band["min_cv"] < CV_CUTS[0]], band[band["min_cv"] > CV_CUTS[1]]
    if len(steady) and len(swingy):
        print(f"   H4 non-scoring, 25-35 minutes, shown picks: steady right {steady['right'].mean():.1%} of {len(steady):,}, "
              f"swingy {swingy['right'].mean():.1%} of {len(swingy):,} (hypothesis: within 5 points of each other)")


# Minutes consistency (an extra exploratory hypothesis, H4): is the edge larger when a player's minutes are steady, beyond how many he plays?
# The cut points are terciles of the 22,614 lines on the discovery nights, fixed here: CV_LOW below CV_CUTS[0], CV_HIGH above CV_CUTS[1].
CV_CUTS = (0.13, 0.20)   # set from the discovery nights' terciles (see minutes_consistency); not to be adjusted


def minutes_consistency(since: str | None = None):
    """Real-line results by how steady his minutes were (standard deviation / average over his previous 10 games), separately for scoring and
    non-scoring stats, and inside the 25-35 minute band so that expected minutes are held about equal."""
    ck = RL.load()
    f = forward_table(ck)
    if since:
        f = f[f["game_date"] >= since]
    m = add_roles(f)
    qs = m["min_cv"].quantile([1 / 3, 2 / 3]).round(3).tolist()
    print(f"minutes CV terciles on these lines: {qs} (fixed cuts used below: {CV_CUTS}); lines {len(m):,}")
    m["steadiness"] = pd.cut(m["min_cv"], [-1, CV_CUTS[0], CV_CUTS[1], 10], labels=["steady", "middling", "swingy"])
    m["band"] = np.where(m["minutes"].isin(["25-30", "30-35"]), "25-35 min", "other minutes")
    for name, by in (("steadiness", ["scoring", "steadiness"]), ("steadiness within 25-35 minutes", ["scoring", "band", "steadiness"])):
        t = summarize(m[m["band"] == "25-35 min"] if "within" in name else m, [c for c in by if c != "band"] if "within" in name else by, min_lines=100)
        print(f"\nBY {name.upper()}:")
        print(t.drop(columns=["gain_lo", "gain_hi"]).round(4).to_string(index=False))
    return m
