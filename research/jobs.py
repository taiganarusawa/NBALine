"""The research jobs (research/PLAN.md has the queue). Each is started in the background with
    python -m research.harness launch NAME research.jobs:FUNCTION '{"arg": value}'
and writes its results to experiments/research/NAME.csv."""
import time
from dataclasses import replace

from nbaline import features as F
from nbaline.modeling import Config
from research.harness import AT_ONCE, POINTS_TUNE, SCREEN, SCREEN_KEYS, TUNE, ab_points, ab_stats


def smoke(seconds: int = 60):
    """Checks that a background job keeps running after the session that started it ends."""
    for i in range(seconds // 10):
        print(f"still running ({(i + 1) * 10}s)", flush=True)
        time.sleep(10)


def with_inputs(cols: list[str]):
    """A change that adds these inputs to a recipe (the ones it doesn't have already)."""
    return lambda cfg, key=None: replace(cfg, features=cfg.features + [c for c in cols if c not in cfg.features])


# ---- 1. A neural-net blend for the stat models. Points has used 70% XGBoost + 30% neural net since the start
# (a real gain, TRAINING.md 3); the other 25 stats are XGBoost alone. Double/triple doubles predict a chance,
# which the blend's neural net (a regression) doesn't, so they're left out.
def nn_blend(name: str = "nn_blend_screen", weight: float = 0.3, keys: list | None = None,
             folds: list | None = None, at_once: int = AT_ONCE):
    def change(cfg: Config, key: str):
        return None if key in F.YES_NO_STATS else replace(cfg, model="ens", ens_w=weight)
    ab_stats(name, change, keys=keys or SCREEN_KEYS, folds=folds or SCREEN, at_once=at_once)


# ---- 2. Tree settings per stat. Every stat model uses the settings tuned for Points (recipes.TUNED).
PARAM_VARIANTS = {
    "deeper": lambda p: {"max_depth": p.get("max_depth", 6) + 2},
    "shallower": lambda p: {"max_depth": max(2, p.get("max_depth", 6) - 2)},
    "more_min_child": lambda p: {"min_child_weight": p.get("min_child_weight", 20) * 2.5},
    "fewer_columns": lambda p: {"colsample_bytree": 0.5},
    "slower": lambda p: {"learning_rate": p.get("learning_rate", 0.05) / 2},
}


def xgb_params(variants: list | None = None, keys: list | None = None, folds: list | None = None,
               prefix: str = "params_screen", at_once: int = AT_ONCE):
    for v in variants or list(PARAM_VARIANTS):
        def change(cfg: Config, key: str, v=v):
            return replace(cfg, params={**cfg.params, **PARAM_VARIANTS[v](cfg.params)})
        print(f"> {v}", flush=True)
        ab_stats(f"{prefix}_{v}", change, keys=keys or SCREEN_KEYS, folds=folds or SCREEN, at_once=at_once)


# ---- 3 onward: candidate inputs (research/candidates.py builds their columns from past games only).
def inputs(name: str, builder: str, keys: list | None = None, folds: list | None = None, points: bool = False,
           at_once: int = AT_ONCE):
    """A/B of extra inputs built by research.candidates.<builder>(rows, keys) -> DataFrame of new columns named
    R_<idea>_<stat>_<what>. Each stat's recipe takes its own stat's columns and minutes' (candidates.for_stat).
    points=True tests the points model instead, with every column built for it."""
    from research import candidates
    made = []   # the new columns' names, known once they're built (before any recipe is changed)

    def columns(df, stats):
        new = getattr(candidates, builder)(df, stats)
        made.extend(new.columns)
        return new

    if points:
        ab_points(name, lambda cfg: with_inputs(candidates.for_stat(made, "PTS"))(cfg),
                  folds=folds or POINTS_TUNE, columns=columns)
    else:
        ab_stats(name, lambda cfg, key: with_inputs(candidates.for_stat(made, key))(cfg), keys=keys,
                 folds=folds or TUNE, columns=columns, at_once=at_once)


# ---- Settings-level changes for the full test: the same change on every stat over the tuning or check seasons.
def recipe_change(name: str, change: str, keys: list | None = None, folds: list | None = None,
                  at_once: int = AT_ONCE, **kw):
    """change: 'nn_blend' (kw: weight), 'min_season' (kw: season), 'recency' (kw: halflife), or
    'params' (kw: variant, a PARAM_VARIANTS name)."""
    makers = {
        "nn_blend": lambda cfg, key: None if key in F.YES_NO_STATS else replace(cfg, model="ens", ens_w=kw.get("weight", 0.3)),
        "min_season": lambda cfg, key: replace(cfg, min_season=kw["season"]),
        "recency": lambda cfg, key: replace(cfg, recency_halflife=kw["halflife"]),
        "params": lambda cfg, key: replace(cfg, params={**cfg.params, **PARAM_VARIANTS[kw["variant"]](cfg.params)}),
    }
    ab_stats(name, makers[change], keys=keys, folds=folds or TUNE, at_once=at_once)


def harness_check():
    """The same recipe on both sides must come out even: checks the A/B plumbing on one stat and season."""
    ab_stats("harness_check", lambda cfg, key: cfg, keys=["TOV"], folds=[2024])


def window_screen(at_once: int = AT_ONCE):
    """Queue 3 in one job: train only on 2020-21 on, then weight recent seasons more (half-life 4 seasons),
    each against the current recipe on the screen stats and season."""
    for name, change, kw in (("window_min2020_screen", "min_season", {"season": 2020}),
                             ("window_recency4_screen", "recency", {"halflife": 4})):
        print(f"> {name}", flush=True)
        recipe_change(name, change, keys=SCREEN_KEYS, folds=SCREEN, at_once=at_once, **kw)


def stakes_followup(at_once: int = AT_ONCE):
    """Season standings, after the full test: the four stats that came out better on 2023-25, checked on
    2025-26 and 2026-27; then Points on 2022-25, and on 2025-26 and 2026-27."""
    inputs("stakes_check", "stakes", keys=["FS", "X3PA", "X2PA", "BS"], folds=[2025, 2026], at_once=at_once)
    inputs("stakes_points", "stakes", points=True, folds=[2022, 2023, 2024])
    inputs("stakes_points_check", "stakes", points=True, folds=[2025, 2026])


def pick_correlation():
    """How same-game picks move together and what it does to entry odds (research/correlation.py)."""
    from research import correlation
    correlation.run()


def correlation_then_fouls(at_once: int = AT_ONCE):
    """The pick-correlation analysis, then the full test of the foul-trouble inputs (all 25 stats, 2023-25)."""
    pick_correlation()
    inputs("foul_full", "fouls", folds=[2023, 2024], at_once=at_once)


def retest_team_load(cut: str = "2026-12-10", min_lines: int = 1500, min_nights: int = 4):
    """Teammate load on real graded lines at tip-off (research/retest_team_load.py)."""
    from research import retest_team_load as rt
    rt.retest_team_load(cut=cut, min_lines=min_lines, min_nights=min_nights)


def tm_mismatch(cut: str = "2026-11-29"):
    """What estimating teammate load before tip-off costs, with the dry run's models (research/retest_team_load.py)."""
    from research import retest_team_load as rt
    rt.tm_mismatch(cut=cut)


def ablation_audit(at_once: int = AT_ONCE, groups: list | None = None):
    """Does each input group already in the models still help on the newest seasons (2025-26 and 2026-27)? For every stat
    that uses a group, the current recipe against the same recipe without it. 'better (real)' means the model is better
    WITHOUT the group, i.e. it may have stopped helping. Saved as audit_<group>.csv."""
    lineups_for = [k for k in F.OTHER_STATS if k not in F.NO_LINEUPS]
    table = {"tracking": (F.TRACKING_REL, sorted(F.WITH_TRACKING)), "shots": (F.SHOTS, sorted(F.WITH_SHOTS)),
             "hustle": (F.HUSTLE, sorted(F.WITH_HUSTLE)), "return": (F.RETURN, sorted(F.WITH_RETURN)),
             "opp_shots": (F.OPP_SHOTS, sorted(F.WITH_OPP_SHOTS)), "inherit": (F.INHERIT, sorted(F.WITH_INHERIT)),
             "lineups": (F.LINEUPS, lineups_for), "team_load": (None, sorted(F.WITH_TEAM_LOAD))}
    for group in groups or list(table):
        feats, keys = table[group]
        print(f"> removing {group} from {len(keys)} stats", flush=True)

        def change(cfg: Config, key: str, feats=feats):
            drop = set(F.team_load_inputs(key) if feats is None else feats)
            return replace(cfg, features=[f for f in cfg.features if f not in drop])

        ab_stats(f"audit_{group}", change, keys=keys, folds=[2025, 2026], at_once=at_once)


def backfill_injury_reports():
    """Save the official injury reports the NBA hasn't deleted yet (research/backfill_injuries.py), with Taiga's OK."""
    from research import backfill_injuries
    backfill_injuries.run()


def injury_reliability():
    """How often each injury-report tag actually played, with accent-free name matching (research/injury_reliability.py)."""
    from research import injury_reliability as ir
    ir.run()


def real_lines():
    """Forward calibration, line movement and time before tip-off on the app's graded lines (research/real_lines.py)."""
    from research import real_lines as rl
    rl.run()


def edge_map():
    """Where the model's edge on real lines lives: by stat, role, usual minutes and confidence (research/edge_map.py)."""
    from research import edge_map as em
    em.run()


def tm_attenuation(cut: str = "2026-11-29"):
    """Does shrinking the pre-game teammate-load inputs help on real lines? (research/retest_team_load.py)"""
    from research import retest_team_load as rt
    rt.tm_attenuation(cut=cut)


def unreported_absences():
    """Rotation players who sat without being flagged out, and whether they can be seen coming (research/unreported_absences.py)."""
    from research import unreported_absences as ua
    ua.run()


def expected_presence(cut: str = "2026-11-29"):
    """Teammate load weighted by each teammate's chance of playing, against the app's and the 0.75 shrinkage (research/expected_presence.py)."""
    from research import expected_presence as ep
    ep.run(cut=cut)


def board_changes():
    """What changes on the board between snapshots in the app's own log (research/board_changes.py)."""
    from research import board_changes as bc
    bc.run()
