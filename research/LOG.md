# Research log

One line per event, newest last. Format: `YYYY-MM-DD HH:MM  what happened` (Pacific time). Times from 17:00 to 18:43 below were corrected on 2026-12-09 18:59 from the result files' save times (they had been estimated).

2026-12-09 16:46  Set up: harness, jobs, plan. Background jobs survive the session that starts them (smoke_test).
2026-12-09 16:47  harness_check: the same recipe on both sides came out exactly even (Turnovers, 2024-25).
2026-12-09 16:48  Started nn_blend_screen (queue 1). Heartbeat every 2 hours at :23.
2026-12-09 16:53  Heartbeat is session cron cf9ff422 (every 2 h at :23). Job waiter: research/wait.py.
2026-12-09 17:00  nn_blend_screen done (13 min): FAILED the screen, 4 of 8 stats lower (needs 5), average -0.00002; only Turnovers clearly better. Queue 1 closed. Starting queue 2 (tree settings).
2026-12-09 17:22  params_screen done (22 min): all 5 variants FAILED the screen (best: 4 of 8 lower, average -0.00003; deeper clearly worse). Queue 2 closed. Starting queue 3 (window_screen).
2026-12-09 17:29  window_screen done (6 min): both FAILED (1 of 8 lower each; min season 2020 worse on average, 4 stats clearly). Queue 3 closed. Built candidates.form (hand-checked: median, slope, fast average match a manual calculation); harness now joins only needed columns (memory). Starting queue 4 (form_screen).
2026-12-09 17:35  form_screen done (3 min): passes the letter of the rule (avg -0.00004, 5 of 8 lower, none worse) but tiny, nothing clearly better. Per the fixed rule: full test on all 25 stats, folds 2023+2024 (form_full).
2026-12-09 17:53  form_full done (18 min): average +0.00000, lower on 12/25, 2 better (real: 2-pt and 3-pt attempts, -0.0002) and 1 worse (real: Pts+Rebs +0.0002): what luck gives over 25 stats. Checking the two on 2025-27 per the rule (form_check), then closing.
2026-12-09 17:56  form_check done: 2-pt/3-pt attempts on 2025-27 are -0.00008 / -0.00002, not clear. Queue 4 closed: no meaningful effect. Built candidates.experience (hand-checked on a rookie and a veteran). Starting queue 5 (exp_screen).
2026-12-09 18:01  exp_screen done (3 min): passes the letter (avg -0.00003, 5 of 8 lower, none worse), tiny. 5-hour limit reset (2% used), weekly 40%. Full test: exp_full, all 25 stats, folds 2023+2024.
2026-12-09 18:19  exp_full done (17 min): average +0.00005, lower on 6/25, 0 clearly better, 5 clearly worse. Queue 5 closed. Shot-making (queue 6) was already tested in TRAINING 4g: closed. Built candidates.stakes (found and fixed a bug where off days broke the running totals; now matches a hand calculation on two games, 98.7% coverage). Starting queue 6b (stakes_screen).
2026-12-09 18:24  stakes_screen done (3 min): PASSED, best so far: avg -0.00017, 7 of 8 lower, 3 clearly better (3-PT attempts -0.00044, PRA -0.00033, FG attempts -0.00023), none worse. Full test: stakes_full, all 25 stats, folds 2023+2024.
2026-12-09 18:43  stakes_full done (18 min): avg -0.00008, 18/25 lower, 4 clearly better (FS, 3PA, 2PA, Blks+Stls), 0 worse (luck gives ~1 each way). Launching stakes_followup: check those 4 on 2025-27, then Points on 2022-25 and 2025-27 (long: Points fits an XGBoost+net ensemble, 2 recipes per fold).
2026-12-09 18:47  stakes_check done: the 4 stats on 2025-27 are all lower (-0.00009 to -0.00024) and none worse (not clear): passes the rule.
2026-12-09 18:52  stakes_points (Points, 2022-25) done: CRPS -0.0028 [-0.0044, -0.0012], better (real); but 2023 was flat (+0.00004), 2022 -0.0025, 2024 -0.0060.
2026-12-09 18:57  stakes_points_check (Points, 2025-27) done: +0.0006 [-0.0018, +0.0031], no clear difference but leaning worse (2025 +0.0006, 2026 +0.0009). Passes the letter of the rule, not convincing. Stakes follow-up done (13 min): writing the proposal.
2026-12-09 19:05  env_screen done (3 min): clearly WORSE: avg +0.00042, 0 of 8 lower, 5 clearly worse. Likely cause: raw league levels fingerprint each season. One retry with only the drift columns (45-day level vs previous 365 days): drift_screen.
2026-12-09 19:10  Wrote Proposal 1 (standings for 4 stat models, not Points) in FINDINGS.md. Built candidates.environment (league level of points, shots, threes, free throws, turnovers, possessions over the previous 14/45/365 days; matches a hand calculation on 3 dates; league points per team-game fell 115.7 -> 113.4 from 2025-26 to 2026-27). Starting queue 6c (env_screen).
2026-12-09 19:10  drift_screen done: avg +0.00010, 1 of 8 lower, nothing better. Queue 6c closed (both versions failed; raw league levels fingerprint seasons). Writing candidates.standings_race (conference rank, games behind the 1st/6th/10th seed, games left).
2026-12-09 19:13  race_screen done (3 min): avg -0.00012, 6 of 8 lower, 2 clearly better (FG attempts -0.00038, PRA -0.00027), none worse. Same size as the plain standings screen (-0.00017). Full test: race_full, all 25 stats, 2023+2024, to compare per stat with stakes_full.
2026-12-09 19:20  standings_race matches a hand calculation on 2 games (conference rank, games behind 1st/6th/10th seed, games left). Started race_screen.
2026-12-09 19:30  race_full done (18 min): avg -0.00006, lower on 15/25, 4 clearly better (FS, 3PA, 2PA, FG attempts), 0 worse: no better than plain standings (same winners, within 0.00003; Blks+Stls weaker). Queue 6d closed: Proposal 1 stays with plain standings.
2026-12-09 19:40  candidates.opponent_load matches a hand calculation (PTS/REB/MIN gaps for one game), 99.6% coverage. Started opl_screen (queue 6e).
2026-12-09 19:36  opl_screen done (3 min): FAILED (avg +0.00004, 3 of 8 lower, Assists clearly worse). Queue 6e closed. Built candidates.fouls (foul-trouble shares); hand-check next.
2026-12-09 19:41  foul_screen done (3 min): passes the letter (avg -0.00004, 7 of 8 lower, none better/worse), tiny. Launching correlation_then_fouls: the pick-correlation analysis (research/correlation.py), then foul_full (all 25 stats, 2023+2024).
