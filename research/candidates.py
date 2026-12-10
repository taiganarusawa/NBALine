"""Candidate model inputs, built from the cached training rows without touching nbaline/. Each builder takes
the rows (and the stats to build for) and returns only NEW columns on the same index, named
R_<idea>_<stat>_<what> (R_<idea>_MIN_<what> for minutes), so a recipe takes just its own stat's columns.

An input for a game uses only the games before it: every column starts from the previous game's value
(shift(1)) before any window. research/jobs.py runs the tests; `python -m research.candidates` checks one
player's values by hand."""
import numpy as np
import pandas as pd

from nbaline import features as F

TREND_WINDOW = 10   # games for the median and the trend
FAST_HALFLIFE = 2   # games: a recent-weighted average that forgets quicker than the model's own (halflife 5)


def form(df: pd.DataFrame, keys: list[str] | None = None) -> pd.DataFrame:
    """Recent form read three more ways, for minutes and each stat in keys: a faster recent-weighted average,
    the median of his last 10 games, and the trend (the line's slope per game) over his last 10. The models
    already have his last 3, 5, 10, 20 and 40, two weighted averages and the spread."""
    d = df[["PLAYER_ID", "GAME_DATE"]].copy()
    sources = {"MIN": df["MIN"], **{k: df["PTS" if k == "PTS" else f"Y_{k}"] for k in (keys or F.OTHER_STATS)}}
    d = d.sort_values(["PLAYER_ID", "GAME_DATE"], kind="stable")
    out = {}
    n = TREND_WINDOW
    t = d.groupby("PLAYER_ID").cumcount().astype(float)   # his game number, 0, 1, 2...
    spread = n * (n * n - 1) / 12                         # sum of squared distances of 10 consecutive numbers from their mean
    for key, col in sources.items():
        prev = col.reindex(d.index).groupby(d["PLAYER_ID"]).shift(1)   # his previous game's value
        by = prev.groupby(d["PLAYER_ID"])
        out[f"R_form_{key}_EWM{FAST_HALFLIFE}"] = _per_player(by.ewm(halflife=FAST_HALFLIFE, min_periods=1).mean())
        out[f"R_form_{key}_MED{n}"] = _per_player(by.rolling(n, min_periods=3).median())
        # slope of the last 10 values against game number: (sum of t*y - mean(t) * sum of y) / spread
        ty = (prev * t).groupby(d["PLAYER_ID"]).rolling(n, min_periods=n).sum()
        y = by.rolling(n, min_periods=n).sum()
        tbar = t.groupby(d["PLAYER_ID"]).rolling(n, min_periods=n).mean()   # the numbers those 10 values sit at
        out[f"R_form_{key}_SLOPE{n}"] = (_per_player(ty) - _per_player(tbar) * _per_player(y)) / spread
    res = pd.DataFrame({name: s.reindex(df.index) for name, s in out.items()}).astype("float32")
    return res


def _per_player(s: pd.Series) -> pd.Series:
    """A grouped rolling/ewm result (indexed by player, then row) back on the row index alone."""
    return s.reset_index(level=0, drop=True)


def experience(df: pd.DataFrame, keys: list[str] | None = None) -> pd.DataFrame:
    """How long he has been in the league, from our own box scores (2017-18 on): the games and seasons he has
    played before tonight, and a flag for players already in the league in 2017-18, whose real experience is
    unknown (their counts are left empty). Young players improve during a season, which averages lag behind.
    Same columns for every stat (the 'ALL' columns)."""
    d = df[["PLAYER_ID", "GAME_DATE", "SEASON"]].sort_values(["PLAYER_ID", "GAME_DATE"], kind="stable")
    first = d.groupby("PLAYER_ID")["SEASON"].transform("min")
    veteran = first == d["SEASON"].min()   # in our data from its first season: his career began earlier
    games = d.groupby("PLAYER_ID").cumcount().astype(float)   # games before this one (the row itself isn't counted)
    # seasons before this one: a new season number each time the player's SEASON changes
    new_season = d["SEASON"].ne(d.groupby("PLAYER_ID")["SEASON"].shift(1)) & d["PLAYER_ID"].eq(d["PLAYER_ID"].shift(1))
    seasons = new_season.astype(float).groupby(d["PLAYER_ID"]).cumsum()
    out = pd.DataFrame({"R_exp_ALL_GAMES": games.where(~veteran), "R_exp_ALL_SEASONS": seasons.where(~veteran),
                        "R_exp_ALL_VET": veteran.astype(float)}, index=d.index)
    return out.reindex(df.index).astype("float32")


def for_stat(columns: list[str], key: str) -> list[str]:
    """The built columns a stat's recipe takes: its own, minutes' and the ones for every stat."""
    return [c for c in columns if c.split("_")[2] in (key, "MIN", "ALL")]


if __name__ == "__main__":
    # Hand check on one player: each value must come from the games before it only.
    rows = F.load_features()
    new = form(rows, ["XFGA"])
    p = rows.index[rows["PLAYER_NAME"] == "Tyrese Maxey"]
    y = rows.loc[p, "Y_XFGA"].to_numpy(float)
    got = new.loc[p]
    i = len(p) - 1
    last10 = y[i - 10:i]
    print("game", rows.loc[p[i], "GAME_DATE"].date(), "median of previous 10:", np.median(last10),
          "->", got[f"R_form_XFGA_MED{TREND_WINDOW}"].iloc[i])
    print("slope of previous 10:", round(np.polyfit(range(10), last10, 1)[0], 4), "->",
          round(float(got[f"R_form_XFGA_SLOPE{TREND_WINDOW}"].iloc[i]), 4))
    ew = pd.Series(y[:i]).ewm(halflife=FAST_HALFLIFE, min_periods=1).mean().iloc[-1]
    print("fast average of all previous games:", round(ew, 4), "->",
          round(float(got[f"R_form_XFGA_EWM{FAST_HALFLIFE}"].iloc[i]), 4))
    print("his first game has no history:", bool(got.iloc[0].isna().all()))


def stakes(df: pd.DataFrame, keys: list[str] | None = None) -> pd.DataFrame:
    """Where the season stands for his team and tonight's opponent: games played, win percentage and rank among
    the 30 teams by win percentage, all counting only games before tonight's date. Starters rest when a seed
    is locked or a season is lost, and young players play more then; nothing in the models knows the standings.
    Same columns for every stat (the 'ALL' columns). Built from data/team_logs.csv (regular season only)."""
    from nbaline.paths import DATA
    t = pd.read_csv(DATA / "team_logs.csv", usecols=["SEASON_ID", "TEAM_ID", "GAME_ID", "GAME_DATE", "WL"],
                    dtype={"GAME_ID": str})
    t["GAME_ID"] = t["GAME_ID"].str.zfill(10)
    t["GAME_DATE"] = pd.to_datetime(t["GAME_DATE"]).astype("datetime64[ns]")
    t["SEASON"] = t["SEASON_ID"] % 10000
    t["WIN"] = (t["WL"] == "W").astype(float)
    parts = {"PLAYED": [], "WINPCT": [], "RANK": []}
    for season, g in t.groupby("SEASON"):
        days = pd.date_range(g["GAME_DATE"].min(), g["GAME_DATE"].max())
        wins = g.pivot_table(index="GAME_DATE", columns="TEAM_ID", values="WIN", aggfunc="sum").reindex(days).fillna(0.0)
        played = g.pivot_table(index="GAME_DATE", columns="TEAM_ID", values="WIN", aggfunc="count").reindex(days).fillna(0.0)
        # standings before each date: everything up to the day before
        w_before, p_before = wins.cumsum().shift(1), played.cumsum().shift(1)
        pct = w_before / p_before.where(p_before > 0)
        for name, m in (("PLAYED", p_before), ("WINPCT", pct), ("RANK", pct.rank(axis=1, ascending=False, method="min"))):
            long = m.stack().rename(name).reset_index()
            long.columns = ["GAME_DATE", "TEAM_ID", name]
            long["SEASON"] = season
            parts[name].append(long.set_index(["SEASON", "GAME_DATE", "TEAM_ID"])[name])
    standings = pd.DataFrame({name: pd.concat(p) for name, p in parts.items()})
    # the opponent: the other team in the same game
    pair = t[["GAME_ID", "TEAM_ID"]].merge(t[["GAME_ID", "TEAM_ID"]], on="GAME_ID", suffixes=("", "_OPP"))
    opp_of = pair[pair["TEAM_ID"] != pair["TEAM_ID_OPP"]].set_index(["GAME_ID", "TEAM_ID"])["TEAM_ID_OPP"]
    me = pd.DataFrame({"SEASON": df["SEASON"], "GAME_DATE": pd.to_datetime(df["GAME_DATE"]).astype("datetime64[ns]"), "TEAM_ID": df["TEAM_ID"],
                       "GAME_ID": df["GAME_ID"].astype(str).str.zfill(10)})
    me["OPP_ID"] = pd.MultiIndex.from_frame(me[["GAME_ID", "TEAM_ID"]]).map(opp_of.to_dict().get)
    key = lambda team: pd.MultiIndex.from_frame(pd.DataFrame({"s": me["SEASON"], "d": me["GAME_DATE"], "t": team}))
    mine = standings.reindex(key(me["TEAM_ID"]))
    theirs = standings.reindex(key(me["OPP_ID"]))
    out = pd.DataFrame({"R_stk_ALL_PLAYED": mine["PLAYED"].to_numpy(), "R_stk_ALL_WINPCT": mine["WINPCT"].to_numpy(),
                        "R_stk_ALL_RANK": mine["RANK"].to_numpy(), "R_stk_ALL_OPP_WINPCT": theirs["WINPCT"].to_numpy(),
                        "R_stk_ALL_OPP_RANK": theirs["RANK"].to_numpy()}, index=df.index)
    return out.astype("float32")


ENV_STATS = ("PTS", "FGA", "FG3A", "FTA", "TOV", "POSS")   # POSS: estimated possessions, FGA + 0.44 FTA - OREB + TOV


def environment(df: pd.DataFrame, keys: list[str] | None = None) -> pd.DataFrame:
    """Where the league's scoring level is right now: the average team's points, shots, threes, free throws,
    turnovers and possessions per game over the previous 14 and 45 days, and the 45-day level against the previous
    365 days. The models learn from 2017-18 on and nothing tells them the league has moved since (this season's
    Points projections run 0.3 high). Same columns for every stat (the 'ALL' columns); counts only games on
    earlier dates. Built from data/team_logs.csv."""
    from nbaline.paths import DATA
    t = pd.read_csv(DATA / "team_logs.csv", usecols=["GAME_DATE", "PTS", "FGA", "FG3A", "FTA", "TOV", "OREB"])
    t["GAME_DATE"] = pd.to_datetime(t["GAME_DATE"]).astype("datetime64[ns]")
    t["POSS"] = t["FGA"] + 0.44 * t["FTA"] - t["OREB"] + t["TOV"]
    daily = t.groupby("GAME_DATE")[list(ENV_STATS)].sum()
    daily["N"] = t.groupby("GAME_DATE").size()
    last = pd.to_datetime(df["GAME_DATE"]).max()
    daily = daily.reindex(pd.date_range(daily.index.min(), max(last, daily.index.max()))).fillna(0.0)
    means = {}
    for days in (14, 45, 365):
        before = daily.rolling(days, min_periods=1).sum().shift(1)   # the previous `days` days, not today
        means[days] = before[list(ENV_STATS)].div(before["N"].where(before["N"] > 0), axis=0)
    env = {}
    for x in ENV_STATS:
        env[f"R_env_ALL_{x}14"] = means[14][x]
        env[f"R_env_ALL_{x}45"] = means[45][x]
        env[f"R_env_ALL_{x}REL"] = means[45][x] / means[365][x] - 1
    env = pd.DataFrame(env)
    out = env.reindex(pd.to_datetime(df["GAME_DATE"]).astype("datetime64[ns]"))
    return out.set_axis(df.index).astype("float32")


def environment_drift(df: pd.DataFrame, keys: list[str] | None = None) -> pd.DataFrame:
    """Only the drift columns of environment(): the league's 45-day level against its previous 365 days. The levels
    themselves tell the trees which season a game is from, and the first test showed they learn that season's quirks."""
    env = environment(df, keys)
    return env[[c for c in env.columns if c.endswith("REL")]].rename(columns=lambda c: c.replace("R_env_", "R_drift_"))


# Eastern Conference teams by NBA team id (the other 15 are Western); fixed since 2017-18.
EAST = {1610612737, 1610612738, 1610612739, 1610612741, 1610612748, 1610612749, 1610612751, 1610612752,
        1610612753, 1610612754, 1610612755, 1610612761, 1610612764, 1610612765, 1610612766}


def standings_race(df: pd.DataFrame, keys: list[str] | None = None) -> pd.DataFrame:
    """The race, not just the record: for his team, its rank in its own conference, how many games it is behind
    (negative: ahead of) the top seed, the 6th seed (the last direct playoff spot) and the 10th seed (the last
    play-in spot), and games left; for tonight's opponent, its conference rank and games behind the 6th seed. All
    from games before tonight's date, built from data/team_logs.csv; a fuller version of stakes()."""
    from nbaline.paths import DATA
    t = pd.read_csv(DATA / "team_logs.csv", usecols=["SEASON_ID", "TEAM_ID", "GAME_ID", "GAME_DATE", "WL"],
                    dtype={"GAME_ID": str})
    t["GAME_ID"] = t["GAME_ID"].str.zfill(10)
    t["GAME_DATE"] = pd.to_datetime(t["GAME_DATE"]).astype("datetime64[ns]")
    t["SEASON"] = t["SEASON_ID"] % 10000
    t["WIN"] = (t["WL"] == "W").astype(float)
    parts = {c: [] for c in ("RANKC", "GB1", "GB6", "GB10", "LEFT")}
    for season, g in t.groupby("SEASON"):
        days = pd.date_range(g["GAME_DATE"].min(), g["GAME_DATE"].max())
        wins = g.pivot_table(index="GAME_DATE", columns="TEAM_ID", values="WIN", aggfunc="sum").reindex(days).fillna(0.0)
        played = g.pivot_table(index="GAME_DATE", columns="TEAM_ID", values="WIN", aggfunc="count").reindex(days).fillna(0.0)
        w, p = wins.cumsum().shift(1), played.cumsum().shift(1)
        margin = 2 * w - p                                            # wins minus losses
        pct = w / p.where(p > 0)
        result = {c: pd.DataFrame(np.nan, index=days, columns=w.columns) for c in parts}
        for conference in (EAST, set(w.columns) - EAST):
            cols = [c for c in w.columns if c in conference]
            pc, mc = pct[cols].fillna(-1.0).to_numpy(), margin[cols].fillna(0.0).to_numpy()
            order = np.argsort(-pc, axis=1, kind="stable")
            seed = np.take_along_axis(mc, order, axis=1)              # wins minus losses of the 1st, 2nd... seed
            rank = pd.DataFrame(pc, index=days, columns=cols).rank(axis=1, ascending=False, method="min")
            result["RANKC"].loc[:, cols] = rank
            for name, k in (("GB1", 1), ("GB6", 6), ("GB10", 10)):
                result[name].loc[:, cols] = (seed[:, [k - 1]] - mc) / 2    # games behind that seed's record
        result["LEFT"] = 82 - p
        started = p.notna()
        for name, m in result.items():
            long = m.where(started | (name == "LEFT")).stack().rename(name).reset_index()
            long.columns = ["GAME_DATE", "TEAM_ID", name]
            long["SEASON"] = season
            parts[name].append(long.set_index(["SEASON", "GAME_DATE", "TEAM_ID"])[name])
    race = pd.DataFrame({name: pd.concat(p) for name, p in parts.items()})
    pair = t[["GAME_ID", "TEAM_ID"]].merge(t[["GAME_ID", "TEAM_ID"]], on="GAME_ID", suffixes=("", "_OPP"))
    opp_of = pair[pair["TEAM_ID"] != pair["TEAM_ID_OPP"]].set_index(["GAME_ID", "TEAM_ID"])["TEAM_ID_OPP"].to_dict()
    me = pd.DataFrame({"SEASON": df["SEASON"], "GAME_DATE": pd.to_datetime(df["GAME_DATE"]).astype("datetime64[ns]"),
                       "TEAM_ID": df["TEAM_ID"], "GAME_ID": df["GAME_ID"].astype(str).str.zfill(10)})
    me["OPP_ID"] = pd.MultiIndex.from_frame(me[["GAME_ID", "TEAM_ID"]]).map(opp_of.get)
    key = lambda team: pd.MultiIndex.from_frame(pd.DataFrame({"s": me["SEASON"], "d": me["GAME_DATE"], "t": team}))
    mine, theirs = race.reindex(key(me["TEAM_ID"])), race.reindex(key(me["OPP_ID"]))
    out = pd.DataFrame({"R_race_ALL_RANKC": mine["RANKC"].to_numpy(), "R_race_ALL_GB1": mine["GB1"].to_numpy(),
                        "R_race_ALL_GB6": mine["GB6"].to_numpy(), "R_race_ALL_GB10": mine["GB10"].to_numpy(),
                        "R_race_ALL_LEFT": mine["LEFT"].to_numpy(), "R_race_ALL_OPP_RANKC": theirs["RANKC"].to_numpy(),
                        "R_race_ALL_OPP_GB6": theirs["GB6"].to_numpy()}, index=df.index)
    return out.astype("float32")


OPP_LOAD_STATS = ("MIN", "PTS", "REB", "AST", "BLK", "STL")   # the opponent's rotation, in what each usually does
ROTATION_MIN = 15                                               # minutes a game that make a player part of a rotation


def opponent_load(df: pd.DataFrame, keys: list[str] | None = None) -> pd.DataFrame:
    """Teammate load (features.py), turned on the opponent: how much of what its rotation usually does is on the
    floor tonight. For each stat, the usual (last-10-game) total over the opponent's rotation players who play tonight,
    minus the recent-weighted average (halflife 5) of that total over its previous games. Negative: the opponent is
    missing rebounders, shot-blockers, scorers. Same columns for every stat (the 'ALL' columns)."""
    from nbaline.paths import DATA
    cols = {x: ("MIN_L10" if x == "MIN" else f"{x}_L10") for x in OPP_LOAD_STATS}
    base = df[list(dict.fromkeys(["GAME_ID", "TEAM_ID", "GAME_DATE", "MIN_L10", *cols.values()]))].copy()
    base["GAME_ID"] = base["GAME_ID"].astype(str).str.zfill(10)
    rotation = base[base["MIN_L10"] >= ROTATION_MIN]
    total = rotation.groupby(["GAME_ID", "TEAM_ID"])[list(dict.fromkeys(cols.values()))].sum()
    games = base.groupby(["GAME_ID", "TEAM_ID"])["GAME_DATE"].first()
    total = total.reindex(games.index).fillna(0.0).join(games).sort_values(["TEAM_ID", "GAME_DATE"])
    usual = total.groupby("TEAM_ID")[list(dict.fromkeys(cols.values()))].transform(
        lambda s: s.shift(1).ewm(halflife=5, min_periods=3).mean())      # the total over its PREVIOUS games
    gap = (total[list(dict.fromkeys(cols.values()))] - usual).rename(columns={v: k for k, v in cols.items()})
    t = pd.read_csv(DATA / "team_logs.csv", usecols=["GAME_ID", "TEAM_ID"], dtype={"GAME_ID": str})
    t["GAME_ID"] = t["GAME_ID"].str.zfill(10)
    pair = t.merge(t, on="GAME_ID", suffixes=("", "_OPP"))
    opp_of = pair[pair["TEAM_ID"] != pair["TEAM_ID_OPP"]].set_index(["GAME_ID", "TEAM_ID"])["TEAM_ID_OPP"].to_dict()
    me = pd.MultiIndex.from_frame(base[["GAME_ID", "TEAM_ID"]])
    opp = pd.MultiIndex.from_arrays([base["GAME_ID"], me.map(opp_of.get)])
    looked = gap[list(OPP_LOAD_STATS)].reindex(opp)
    out = pd.DataFrame({f"R_opl_ALL_{x}": looked[x].to_numpy() for x in OPP_LOAD_STATS}, index=df.index)
    return out.astype("float32")


def fouls(df: pd.DataFrame, keys: list[str] | None = None) -> pd.DataFrame:
    """Foul trouble: the share of his last 20 games with 5 or more fouls and with 6 (fouled out), and his average fouls in
    his last 5. A player who fouls out or sits in foul trouble loses minutes in a way his average minutes don't show.
    Same columns for every stat (the 'ALL' columns); each starts from his previous game."""
    d = df[["PLAYER_ID", "GAME_DATE", "Y_XPF"]].sort_values(["PLAYER_ID", "GAME_DATE"], kind="stable")
    prev = d.groupby("PLAYER_ID")["Y_XPF"].shift(1)
    by = lambda s: s.groupby(d["PLAYER_ID"])
    five, six = (prev >= 5).astype(float).where(prev.notna()), (prev >= 6).astype(float).where(prev.notna())
    out = pd.DataFrame({
        "R_foul_ALL_PF5_L20": by(five).rolling(20, min_periods=5).mean().reset_index(level=0, drop=True),
        "R_foul_ALL_PF6_L20": by(six).rolling(20, min_periods=5).mean().reset_index(level=0, drop=True),
        "R_foul_ALL_PF_L5": by(prev).rolling(5, min_periods=3).mean().reset_index(level=0, drop=True)})
    return out.reindex(df.index).astype("float32")
