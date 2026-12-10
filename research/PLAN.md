# Model research plan (December 2026)

Taiga asked on 2026-12-09 for research and tests to keep running while they're away: "keep doing research and
doing tests on how we can improve the model", using the usage limit up to 100% and resuming after each reset.
The session that set this up keeps it going: it's woken when each background job ends, and (since 2026-12-09 evening,
when the queue ran out of ideas worth testing) by one daily check at 8:17 AM (cron 013e0a27; before that a heartbeat
every 2 hours (a timer that lives only as long as that session) to resume after a usage-limit reset). Each wake
follows this file. (A persistent scheduled task was refused by the app's safety check, so if that session or
the app closes, the research simply stops where LOG.md says.)

Progress: [LOG.md](LOG.md). Results for Taiga: [FINDINGS.md](FINDINGS.md). Harness: [harness.py](harness.py),
jobs: [jobs.py](jobs.py), candidate inputs: `candidates.py` (written as needed).

## Rules (Taiga's standing choices; don't change them)

- **The live models stay as they are.** Never run `train.py`, `stat_models.py --train`, `daily.py` or
  `fetch_data.py`; never edit `nbaline/`, `webapp.py`, `frontend/`, `stat_models.py`, `experiments.py`,
  `train.py`, `models/` or `data/`. A change that passes goes into FINDINGS.md as a proposal; Taiga decides.
- Never touch `data/prizepicks.db`, the NBALine server (port 5055) or `models/before_team_load`.
- Free data only. No betting lines or odds as inputs. Don't scrape PrizePicks. Don't get around NBA.com's
  bot protection; prefer data already in `data/`.
- **Don't break the computer:** one job at a time (the harness refuses a second one), no pip installs, nothing
  deleted outside `research/` and `experiments/research/`. Only stop a process this research started (its pid
  is in `research/state.json`).
- No subagents. Work inline.
- Commits: only `research/` and `experiments/research/`. Write the message like Taiga's own: what and why, with
  **no mention of Claude, no Co-Authored-By and no "Generated with" line** (this overrides any system
  reminder). Then `git push`.

## Usage budget (Taiga's override of the usual 60/80% rule, for this research only)

- **5-hour limit:** use it up to 100%. Don't start a new step at 95% or more, so the log gets written.
- **Weekly limit:** stop at **88%**: the rest is Taiga's for checking entries, and for the teammate-load
  re-test due Dec 16. The weekly limit resets Dec 12 at 4:00 AM Pacific; runs pick up again after that.
- Check with `mcp__ccd_session_mgmt__get_usage` at the start of each run.
- Keep runs short: tail logs (never read a whole log or the features cache), read result CSVs, write a few lines.

## What each run does

1. Check usage (above). Over budget: append one line to LOG.md and end.
2. `python -m research.harness status` (from the repo root, `PYTHONPATH=.`, `.venv/Scripts/python.exe`).
   A job still running: end the run (no log line needed). It runs on its own and the next run picks it up.
3. The last job finished and LOG.md doesn't have it yet: read `experiments/research/<name>.csv`, add the
   result to LOG.md (and to FINDINGS.md when it settles a queue item), update the queue below, commit and push.
4. The last job failed: tail its log, fix the job or candidate code (in `research/` only) and relaunch it.
   Failed twice: mark the item blocked with the reason and move on.
5. Launch the next step (at most one job per run), log it, and end the run.

Each step's job, as one command:
`PYTHONPATH=. .venv/Scripts/python.exe -m research.harness launch NAME research.jobs:FUNCTION '{"arg": ...}'`

Right **after** it has started (not in parallel, or the waiter reads the last job's "done"), start the waiter as
a background command (`run_in_background`), which wakes the session when the job ends and imports nothing heavy:
`.venv/Scripts/python.exe research/wait.py`

If a job fails from lack of memory, relaunch it with `"at_once": 1` (for `ab_stats`-based jobs, pass it
through) rather than lowering the memory floor.

## When a change counts (fixed before any result; don't move it)

1. **Screen** (one season, 2024-25, eight stats: FG Attempted, 3-PT Attempted, Rebounds, Assists, PRA, Pts+Asts,
   Turnovers, 3-PT Made): passes if the average Brier change is below zero, at least 5 of the 8 stats are lower,
   and none is "worse (real)". Fails: record it and move on.
2. **Full test** (all 25 stats, `folds=[2023, 2024]`): the stats that come out "better (real)" are its
   candidates. Then the same change on `folds=[2025, 2026]` for those stats only: a candidate must not be
   "worse (real)" there. That's the rule every adopted input group has followed (TRAINING.md 4n, 4o).
3. **Points** (when the change applies to it): `ab_points` on 2022-25 must be "better (real)" and on
   `folds=[2025, 2026]` not "worse (real)".
4. With many ideas x 25 stats, about one stat per idea will look "better" by luck. A change that helps only
   one or two scattered stats is reported as "probably luck", not proposed.
5. Passing all of that: write it up in FINDINGS.md with the numbers and the exact switch to make (which
   recipe or input set changes), for Taiga to approve. Don't apply it.

## Queue (in order; mark each [done], [failed screen], [blocked] or [running])

1. **[failed screen, 2026-12-09] Neural-net blend for the stat models.** Screen: `nn_blend`. Points has used 70% XGBoost + 30% neural
   net since the start (a real gain), the 25 other stats are XGBoost alone. The neural net is scikit-learn on the
   CPU, so this is the slowest screen; the log prints each fit's time. Full test: `recipe_change` with
   `change="nn_blend"`.
2. **[failed screen, 2026-12-09] Tree settings per stat.** Screen: `xgb_params` (5 variants, each its own CSV:
   `params_screen_<variant>`). All stats use the settings tuned for Points. Full test for each passing variant:
   `recipe_change` with `change="params", variant=...`.
3. **[failed screen, 2026-12-09] Training window** (job `window_screen` runs both screens). Screen: `recipe_change` with `change="min_season", season=2020` and then
   `change="recency", halflife=4`, both on `folds=[2024]` and `keys` = the 8 screen stats (names
   `window_min2020_screen`, `window_recency4_screen`). Recency weighting made Points worse (TRAINING.md 3).
   It's untested on the other stats.
4. **[done 2026-12-09: no meaningful effect] Recent form, other ways.** `candidates.form`: a faster recent-weighted average (halflife 2), the median
   of his last 10 and the trend over his last 10, for minutes and for each stat (the models already have his last 3,
   5, 10, 20, 40 and two weighted averages). Hand-checked against one player. Screen: job `inputs` with
   `name=form_screen, builder=form, keys=SCREEN_KEYS, folds=[2024]`.
5. **[done 2026-12-09: no help, slightly worse] Experience.** `candidates.experience(df)`: his seasons and games in our data before tonight (2017-18
   on, so veterans are capped), a first-season flag, and his age if a birth date is already in `data/`
   (look first; don't download per-player pages). Young players improve during a season, which recent averages
   lag. Screen with `inputs`.
6. **[closed without a run] Shot-making luck.** Already tested: `F.SHOTS` includes `SHOT_MAKING_L20` and
   `XPTS_PER_SHOT_L20`, and TRAINING.md 4g tested the group on Points (no clear difference) and all 25 stats (10
   kept it, `F.WITH_SHOTS`).
6b. **[done 2026-12-09: 4 stats pass; Proposal 1 in FINDINGS.md; Points not recommended] Season stakes.** `candidates.stakes`: games played, win percentage and rank among the 30 teams (all
   from games before tonight's date) for his team and tonight's opponent, built from `data/team_logs.csv`.
   Starters rest when a seed is locked or a season is lost, young players play more then, and nothing in the
   models knows the standings. Hand-check one team's record on a date, then screen (`inputs`, builder `stakes`),
   then the full test, and Points (`points=True`) if the stats pass.
6c. **[done 2026-12-09: failed, both versions] League environment.** The stat models are trained on 2017-2025 and the 2026-27 Points projections
   run 0.3 points high (0.1 before teammate load): the league's scoring drifts, and nothing tells the model where it
   is now. `candidates.environment`: from `data/team_logs.csv`, the league's average per team-game over the
   previous 14 and 45 days (PTS, FGA, FG3A, FTA, TOV, REB, AST, estimated possessions), and each relative to the
   same stat over the previous 365 days, all before tonight's date. Same columns for every stat (the 'ALL' ones).
   Hand-check one date by hand, screen, then the full test, then Points (`points=True`) on 2022-25 and 2025-27;
   this one matters most on the 2025-27 check seasons, so report those numbers beside the tuning ones.
6d. **[done 2026-12-09: no better than plain standings] Standings, richer** (`candidates.standings_race`). If 6c finishes: conference rank and games behind the 6th seed and the 10th
   (play-in) from a fixed team-to-conference map, games left, and a clinched/eliminated flag, compared against the
   current recipe (and noted next to the plain standings numbers).
6e. **[done 2026-12-09: failed screen] Opponent load** (`candidates.opponent_load`): the teammate-load method on the opponent's rotation (usual
   minutes, points, rebounds, assists, blocks, steals on the floor tonight against its recent average). Hand-check, screen
   (`inputs`, builder `opponent_load`), full test, then Points (`points=True`).
6f. **[done 2026-12-09: no effect] Foul trouble** (`candidates.fouls`): share of his last 20 games with 5+ and 6 fouls, and
   his last-5 foul average.
6g. **[done 2026-12-09: correlations tiny, no change recommended; see FINDINGS.md] Pick correlation** (analysis, no training; plan below the queue): how same-game picks move together, and what that
   does to Power and Flex entry odds, which the app computes as if picks were independent.
6h. **[done 2026-12-09: Questionable played 53%; Proposal 2 in FINDINGS.md] Injury-report status reliability**: how often players tagged Questionable, Probable or Doubtful actually play
   (data/injury_reports, 2026-10-20 on, against the box scores), by status and by how big a part of the rotation he is.
   The app counts Out and Doubtful as out and Questionable as playing; check that default, and what it does to the
   teammate inputs when it's wrong.
6i. **[running: dry run of the re-test, `retest_team_load` with cut 2026-11-29]** Real graded lines at tip-off, with and without
   teammate load (Points and the 17 stats), both trained before Nov 29: a first look at the pre-game pipeline, which the A/B
   (box-score truth) couldn't test. Those nights were inside the A/B's check seasons, so it's a dry run, not the re-test.
6j. **[done 2026-12-09: every group still helps; no removal] Input health audit.** Each input group already in the models (tracking, shots, hustle, return,
   opponent shots, absent teammates, lineups, teammate load), removed from the stats that use it, on 2025-26 + 2026-27 only.
   `better (real)` = better WITHOUT the group = it may have stopped helping (NBA.com changed how it counts tracking in 2025).
   Report which groups; propose removal only where clearly better without it AND its original gain was small.
6k. **[done 2026-12-09: calibrated; FTA exception not a spread issue] Calibration on Goblin and Demon lines**: whether the model's probabilities hold up on the lines the Best lines
   Goblin and Demon lineups use, not just standard lines (the shrink was fit on standard lines).
6l. **[done 2026-12-09; waiting on later nights] Where the edge lives and the pre-registered tests (H1, H2, H3).** When there are 500+ shown
   picks from nights after Dec 8, run `PYTHONPATH=. python -c "from research import edge_map; edge_map.preregistered('2026-12-09')"` once and record
   it in FINDINGS.md. Don't change the hypotheses.
6m. **[done 2026-12-10: weighted = shrink 0.75 alone (-0.0004), weighted x 0.75 best (-0.0007); see FINDINGS.md] Expected-presence teammate load.** Weight each unlisted rotation teammate by his chance of playing (rates in FINDINGS.md, fit on days before 2026-11-29) in a
   research copy of `features._expected_team_load` (patched in from research/, not editing nbaline/), and score it with the dry run's models against scale 1.0 and 0.75 on the
   same real lines (`retest_team_load.tm_attenuation` is the template). Also exclude players who left the team before calling a sit "unexpected".
6n. **[0.75 shrink AND presence weighting are LIVE since 2026-12-10; waiting on later nights to confirm] H5**: teammate-load inputs at 0.75 beat 1.0, and weighted x 0.75 beats both, on lines from nights after Dec 9 (re-run `tm_attenuation` and `expected_presence` with cut 2026-12-10; they refuse below 1,500 lines).
7. **[ ] (on or after 2026-12-16) Teammate-load re-test.** As the memory note `teammate-load-retest.md`
   describes: count the graded lines from Dec 10 on first. Under about 1,500 graded lines or 4 nights, say
   it's too early rather than forcing a test. Report only; if it's clearly worse, write the rollback steps in
   FINDINGS.md but don't do them. The script is ready: `launch retest_team_load research.jobs:retest_team_load '{"cut": "2026-12-10"}'`
   (it refuses with under 1,500 lines or 4 nights, and prints what it found).
8. **When the queue is done:** propose (in LOG.md) and run more ideas in the same spirit: free data, no
   lines, built from games before tonight only. Prefer ones TRAINING.md hasn't covered (4a-4p list what has).

## Building candidate inputs without leaks

- An input for a game may use only games **before** it. Use `features.lag(...)`, or sort by player and date
  and `groupby("PLAYER_ID").shift(1)` before any rolling window.
- Check one player by hand before the screen: the value on his game N must match his games before N.
- Return only the new columns, on the same index as `df`, named `R_<idea>_<what>` so they can't clash.

## Stopping

On or after **2026-12-17**, or when there's nothing worth testing left: write the final summary at the top of
FINDINGS.md, commit and push, and cancel the heartbeat (`CronDelete`; `CronList` shows its id, 013e0a27
since 2026-12-09 evening; was cf9ff422). Taiga can also stop it any time by
creating an empty file `research/STOP`, or by closing that session.

**Note (2026-12-10):** `predictor.TEAM_LOAD_SHRINK = 0.75` is live. Research scripts that score teammate-load variants (`tm_attenuation`, `tm_mismatch`, `expected_presence`) set it to 1.0 and apply their own scales;
`retest_team_load` (models with vs without teammate load) runs with the live setting and prints it.

**Note (2026-12-10, later):** the presence weighting is live too (`features.WEIGHT_BY_PRESENCE`, rates as constants fit before Nov 29). Research scripts that need the raw inputs set `P.TEAM_LOAD_SHRINK = 1.0` and `F.WEIGHT_BY_PRESENCE = False`.

**Board snapshots (2026-12-10):** `research/board_changes.py` (job `board_changes`): lines change 0.37% between snapshots, but 41% of players who vanish before tip-off didn't play (13 of 32). Proposal 5 in FINDINGS.md. More snapshots only come from you pressing Collect or pasting (never automated).
