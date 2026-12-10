"""How picks from the same game move together, and what that does to entry odds.

The app prices a lineup as if its picks were independent (payouts.hit_distribution). Teammates share minutes and
pace, opponents share a game script, so they aren't. This measures it from past box scores, with no model: each
player's result against his usual (recent-weighted average, scaled by his spread), pair by pair, then what a
measured correlation does to the chance of hitting a Power or Flex entry.

Players with 20+ minutes a game (the ones with lines), seasons 2022-23 on. Run it with
    python -m research.harness launch pick_correlation research.jobs:pick_correlation
Results: experiments/research/pick_correlation_pairs.csv and pick_correlation_entries.csv."""
import numpy as np
import pandas as pd
from scipy.stats import multivariate_normal, norm

from nbaline import features as F
from nbaline.paths import EXPERIMENTS
from nbaline.pickem import payouts as PO

OUT = EXPERIMENTS / "research"
STATS = {"PTS": "PTS", "REB": "Y_REB", "AST": "Y_AST", "FG3M": "Y_FG3M", "PRA": "Y_PRA"}
FIRST_SEASON, MIN_MINUTES = 2022, 20


def pair_table() -> pd.DataFrame:
    """For every pair of different players in one game and every pair of stats: how their results against their usual
    move together, for teammates and for opponents."""
    df = F.load_features()
    need = (["GAME_ID", "PLAYER_ID", "TEAM_ID", "SEASON", "MIN_L10"] + list(STATS.values())
            + [f"{k}_EWM" for k in STATS] + [f"{k}_STD_L10" for k in STATS])
    rows = df.loc[(df["SEASON"] >= FIRST_SEASON) & (df["MIN_L10"] >= MIN_MINUTES), list(dict.fromkeys(need))]
    del df
    cols = {}
    for key, col in STATS.items():
        usual, spread = rows[f"{key}_EWM"], rows[f"{key}_STD_L10"].clip(lower=0.5)
        cols[f"z_{key}"] = ((rows[col] - usual) / spread).clip(-4, 4)
        cols[f"o_{key}"] = (rows[col] > np.floor(usual) + 0.5).astype("float32").where(usual.notna() & rows[col].notna())
    base = rows[["GAME_ID", "PLAYER_ID", "TEAM_ID"]].join(pd.DataFrame(cols)).dropna().astype(
        {c: "float32" for c in cols})
    pairs = base.merge(base, on="GAME_ID", suffixes=("_x", "_y"))
    pairs = pairs[pairs["PLAYER_ID_x"] != pairs["PLAYER_ID_y"]]
    pairs["relation"] = np.where(pairs["TEAM_ID_x"] == pairs["TEAM_ID_y"], "teammates", "opponents")
    out = []
    for relation, group in pairs.groupby("relation"):
        for a in STATS:
            for b in STATS:
                x, y = group[f"z_{a}_x"].to_numpy(), group[f"z_{b}_y"].to_numpy()
                ox, oy = group[f"o_{a}_x"].to_numpy(), group[f"o_{b}_y"].to_numpy()
                out.append(dict(relation=relation, stat_a=a, stat_b=b, n_pairs=len(group) // 2,
                                rho_z=float(np.corrcoef(x, y)[0, 1]), phi_over=float(np.corrcoef(ox, oy)[0, 1])))
    res = pd.DataFrame(out)
    # the chance both picks hit when each has chance p, against independence, if the two move together with rho_z
    for p in (0.55, 0.60, 0.65):
        res[f"both_{int(p * 100)}"] = [both_hit(p, r) for r in res["rho_z"]]
        res[f"vs_indep_{int(p * 100)}"] = res[f"both_{int(p * 100)}"] / p ** 2 - 1
    return res


def both_hit(p: float, rho: float) -> float:
    """P(two picks that each hit with chance p both hit) when their results are jointly normal with correlation rho."""
    a = norm.ppf(p)
    return float(multivariate_normal(mean=[0, 0], cov=[[1, rho], [rho, 1]]).cdf([a, a]))


def entry_effects(pairs: pd.DataFrame, draws: int = 400_000, seed: int = 1) -> pd.DataFrame:
    """Expected return per $1 and chances of cashing and profit for a few entries, picks independent against picks
    that move together as measured: all legs from one game, half from each team. Gaussian copula; every pick has the
    same chance p."""
    rng = np.random.default_rng(seed)
    mean = lambda rel: float(pairs[pairs["relation"] == rel]["rho_z"].mean())
    rho_mates, rho_opps = mean("teammates"), mean("opponents")
    rows = []
    for kind, n in (("power", 2), ("power", 3), ("flex", 5), ("flex", 6)):
        for p in (0.55, 0.60, 0.65):
            for scenario, rho_matrix in (("independent", None),
                                         ("one game, half from each team", _matrix(n, rho_mates, rho_opps))):
                if rho_matrix is None:
                    hits = np.sum(rng.random((draws, n)) < p, axis=1)
                else:
                    z = rng.multivariate_normal(np.zeros(n), rho_matrix, size=draws)
                    hits = np.sum(z < norm.ppf(p), axis=1)
                dist = np.bincount(hits, minlength=n + 1) / draws
                mult = np.array([PO.multiplier(PO.DEFAULT_PAYOUTS, kind, n, k) for k in range(n + 1)])
                rows.append(dict(entry=f"{n}-pick {kind}", p_each=p, legs=scenario, ev=float((dist * mult).sum()),
                                 p_cash=float(dist[mult > 0].sum()), p_all=float(dist[-1])))
    res = pd.DataFrame(rows)
    res.attrs["rho_teammates"], res.attrs["rho_opponents"] = rho_mates, rho_opps
    return res


def _matrix(n: int, rho_mates: float, rho_opps: float) -> np.ndarray:
    """Correlations for n legs split between two teams in one game: teammates rho_mates, opponents rho_opps."""
    team = np.arange(n) % 2
    m = np.where(team[:, None] == team[None, :], rho_mates, rho_opps).astype(float)
    np.fill_diagonal(m, 1.0)
    return m


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    pairs = pair_table()
    pairs.to_csv(OUT / "pick_correlation_pairs.csv", index=False)
    summary = pairs[pairs["stat_a"] == pairs["stat_b"]].round(4)
    print(summary.to_string(index=False), flush=True)
    effects = entry_effects(pairs)
    effects.to_csv(OUT / "pick_correlation_entries.csv", index=False)
    print(f"\naverage correlation: teammates {effects.attrs['rho_teammates']:+.4f}, "
          f"opponents {effects.attrs['rho_opponents']:+.4f}")
    print(effects.round(4).to_string(index=False), flush=True)
