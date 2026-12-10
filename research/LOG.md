# Research log

One line per event, newest last. Format: `YYYY-MM-DD HH:MM  what happened` (Pacific time).

2026-12-09 16:46  Set up: harness, jobs, plan. Background jobs survive the session that starts them (smoke_test).
2026-12-09 16:47  harness_check: the same recipe on both sides came out exactly even (Turnovers, 2024-25).
2026-12-09 16:48  Started nn_blend_screen (queue 1). Heartbeat every 2 hours at :23.
2026-12-09 16:53  Heartbeat is session cron cf9ff422 (every 2 h at :23). Job waiter: research/wait.py.
2026-12-09 17:03  nn_blend_screen done (13 min): FAILED the screen, 4 of 8 stats lower (needs 5), average -0.00002; only Turnovers clearly better. Queue 1 closed. Starting queue 2 (tree settings).
2026-12-09 17:30  params_screen done (22 min): all 5 variants FAILED the screen (best: 4 of 8 lower, average -0.00003; deeper clearly worse). Queue 2 closed. Starting queue 3 (window_screen).
2026-12-09 17:55  window_screen done (6 min): both FAILED (1 of 8 lower each; min season 2020 worse on average, 4 stats clearly). Queue 3 closed. Built candidates.form (hand-checked: median, slope, fast average match a manual calculation); harness now joins only needed columns (memory). Starting queue 4 (form_screen).
2026-12-09 18:10  form_screen done (3 min): passes the letter of the rule (avg -0.00004, 5 of 8 lower, none worse) but tiny, nothing clearly better. Per the fixed rule: full test on all 25 stats, folds 2023+2024 (form_full).
2026-12-09 18:35  form_full done (18 min): average +0.00000, lower on 12/25, 2 better (real: 2-pt and 3-pt attempts, -0.0002) and 1 worse (real: Pts+Rebs +0.0002): what luck gives over 25 stats. Checking the two on 2025-27 per the rule (form_check), then closing.
2026-12-09 18:55  form_check done: 2-pt/3-pt attempts on 2025-27 are -0.00008 / -0.00002, not clear. Queue 4 closed: no meaningful effect. Built candidates.experience (hand-checked on a rookie and a veteran). Starting queue 5 (exp_screen).
2026-12-09 19:15  exp_screen done (3 min): passes the letter (avg -0.00003, 5 of 8 lower, none worse), tiny. 5-hour limit reset (2% used), weekly 40%. Full test: exp_full, all 25 stats, folds 2023+2024.
2026-12-09 19:50  exp_full done (17 min): average +0.00005, lower on 6/25, 0 clearly better, 5 clearly worse. Queue 5 closed. Shot-making (queue 6) was already tested in TRAINING 4g: closed. Built candidates.stakes (found and fixed a bug where off days broke the running totals; now matches a hand calculation on two games, 98.7% coverage). Starting queue 6b (stakes_screen).
2026-12-09 20:05  stakes_screen done (3 min): PASSED, best so far: avg -0.00017, 7 of 8 lower, 3 clearly better (3-PT attempts -0.00044, PRA -0.00033, FG attempts -0.00023), none worse. Full test: stakes_full, all 25 stats, folds 2023+2024.
2026-12-09 20:30  stakes_full done (18 min): avg -0.00008, 18/25 lower, 4 clearly better (FS, 3PA, 2PA, Blks+Stls), 0 worse (luck gives ~1 each way). Launching stakes_followup: check those 4 on 2025-27, then Points on 2022-25 and 2025-27 (long: Points fits an XGBoost+net ensemble, 2 recipes per fold).
