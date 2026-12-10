# Research log

One line per event, newest last. Format: `YYYY-MM-DD HH:MM  what happened` (Pacific time).

2026-12-09 16:46  Set up: harness, jobs, plan. Background jobs survive the session that starts them (smoke_test).
2026-12-09 16:47  harness_check: the same recipe on both sides came out exactly even (Turnovers, 2024-25).
2026-12-09 16:48  Started nn_blend_screen (queue 1). Heartbeat every 2 hours at :23.
2026-12-09 16:53  Heartbeat is session cron cf9ff422 (every 2 h at :23). Job waiter: research/wait.py.
2026-12-09 17:03  nn_blend_screen done (13 min): FAILED the screen, 4 of 8 stats lower (needs 5), average -0.00002; only Turnovers clearly better. Queue 1 closed. Starting queue 2 (tree settings).
2026-12-09 17:30  params_screen done (22 min): all 5 variants FAILED the screen (best: 4 of 8 lower, average -0.00003; deeper clearly worse). Queue 2 closed. Starting queue 3 (window_screen).
