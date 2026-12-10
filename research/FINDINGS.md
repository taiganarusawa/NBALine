# Research findings (December 2026)

What the research has tested since Dec 9, 2026, and what it would change. **Nothing here is switched on:** the
live models are unchanged until Taiga approves a proposal below. How each test works: [PLAN.md](PLAN.md).

## Summary

(Written when the research ends.)

## Proposals waiting for approval

None yet.

## Results

| Idea | Test | Result |
|---|---|---|
| Neural-net blend (70% XGBoost + 30% net) on the stat models | Screen: 8 stats, 2024-25, Brier at his usual line | Failed. Lower on 4 of 8 stats (needed 5); average change -0.00002. Only Turnovers is clearly better (-0.0004), and 1 in 8 by luck is expected. Rebounds, 3-PT Made and 3-PT Attempted leaned worse (+0.0002 to +0.0003, not clear). Not tested further. |
| Tree settings per stat (5 variants of the settings tuned for Points) | Screen: 8 stats, 2024-25 | Failed, all five. Deeper trees were clearly worse (higher on all 8 stats, 4 clearly). Shallower, a higher minimum leaf size, fewer columns per tree and a slower learning rate were lower on only 3-4 of 8 stats, average within 0.00003 of the current settings. The settings from Points tuning are already at a flat optimum for the stats. |
| Training window: only 2020-21 on, or recent seasons weighted more (half-life 4 seasons) | Screen: 8 stats, 2024-25 | Failed, both. Lower on 1 of 8 stats each; 2020-onward worse on average (+0.00028, 4 stats clearly worse), recency weighting +0.00016 (1 clearly worse). More past seasons helps the stats, as it does Points. |
| Recent form, three more ways (faster average, median of last 10, trend over last 10), for minutes and each stat | Screen: 8 stats, 2024-25; full: all 25 stats, 2023-24 + 2024-25; check: the two winners on 2025-27 | No meaningful effect. Screen: average -0.00004 (5 of 8 lower). Full test: average +0.00000, lower on 12 of 25; 2 stats clearly better (2-pt and 3-pt attempts, -0.0002), 1 clearly worse (Pts+Rebs, +0.0002): what luck gives over 25 tests. On 2025-27 the two winners were -0.00008 and -0.00002, not clear. The models' existing last-3/5/10/20/40, weighted averages and spread already carry what these add. Not proposed. |
| Experience: games and seasons he has played in our data (2017-18 on), with players already in the league in 2017-18 flagged as veterans | Screen: 8 stats, 2024-25; full: all 25 stats, 2023-24 + 2024-25 | No help, slightly worse. Screen: -0.00003 (5 of 8 lower). Full test: average +0.00005, lower on 6 of 25, none clearly better, 5 clearly worse (free throws attempted and made most, +0.0003 to +0.0004). Not proposed. |
| Season standings: games played, win percentage and rank among the 30 teams for his team and tonight's opponent (before tonight's date) | Screen: 8 stats, 2024-25; full: all 25 stats, 2023-24 + 2024-25 | Passed the full test: average -0.00008, lower on 18 of 25, 4 clearly better (Fantasy Score -0.00047, 3-PT Attempted -0.00033, Two Pointers Attempted -0.00026, Blks+Stls -0.00020) and none worse; luck would give about one better and one worse. Effects are small (about 0.1-0.2% of Brier), comparable to the absent-teammate inputs. Next: those four on 2025-27, then Points (see below when done). |
