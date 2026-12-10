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
