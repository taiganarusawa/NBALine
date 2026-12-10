# Research findings (December 2026)

What the research has tested since Dec 9, 2026, and what it would change. **Nothing here is switched on:** the
live models are unchanged until Taiga approves a proposal below. How each test works: [PLAN.md](PLAN.md).

## Summary (written 2026-12-09 evening; updated as the research continues)

**Nothing in your live models was changed.** Two small proposals wait for your OK (below). Everything else was a test of an
idea, an audit, or a measurement.

- **What passed:** season standings (games played, win percentage and rank for his team and tonight's opponent) helped
  4 stat models (Fantasy Score, 3-PT and 2-PT attempts, Blks+Stls) by 0.1-0.2% of Brier, clearly on 2023-25 and lower again
  on 2025-27. Points was better on 2022-25 but not on 2025-27, so it's not proposed. Proposal 1.
- **What failed (12):** neural-net blend for the stat models; five tree-setting variants; training only on recent seasons;
  recent-season weighting; recent form three more ways; experience; the league's scoring level (two versions, clearly
  worse: it fingerprints seasons); the sharper playoff-race standings (no better than plain); opponent load; foul trouble.
  Shot-making luck was already in the models (`TRAINING.md` 4g).
- **What the measurements say:**
  - Every input group already in the models still helps on 2025-26 and 2026-27, including tracking after NBA.com changed
    its counting; lineups and teammate load most.
  - **Teammate load is about neutral on real lines at tip-off.** The pre-game estimate of who plays costs about as much
    (Brier +0.0006) as the input gains in the tests that used the true roster. The dry run on 7,013 real lines was
    inconclusive (+0.0008, [-0.0012, +0.0018]). It's not harmful; the Dec 16 re-test will probably be inconclusive too.
  - **The biggest lever is knowing who plays, and at tip-off that means absences nobody flagged.** Rotation players tagged Questionable played 56% of
    the time (150 days; the app treats them as playing), and 59% of morning Questionable players are still Questionable at 5 PM, so Proposal 2 helps checks
    made earlier in the day. At tip-off the cost is mostly rotation players who sat without being on the report (58% of it from 21% of lines).
  - Same-game picks barely move together (average correlation +0.0175 for teammates, +0.004 for opponents), so pricing a
    lineup as independent picks is accurate to about 1%.
  - Goblin and Demon probabilities are already well calibrated on 8,500-10,800 graded lines each (Demons 25.3% said, 25.5%
    hit; Goblins 59.0% and 60.2%), so leaving them out of the shrink, as the app does, is right. Standard lines are
    over-confident without the shrink (said 35% hit 44%; said 64% hit 55%), which is what the shrink fixes.
    Free Throws Attempted is off in a consistent direction on both (Goblins +9, Demons -7 points); a spread correction doesn't
    fix it (the line seems to carry information the model lacks), so no change.
- **Why it matters:** the models are close to what the free box-score data can support; the remaining gains are in what
  isn't known before tip-off (late scratches, Questionable players) and in new information, not new transforms of old numbers.

## Proposals waiting for approval

**Proposal 1: season standings for four stat models (small gain, low risk).** Not applied.

- **What:** each model gets five inputs built from games before tonight's date: his team's games played, win
  percentage and rank among the 30 teams, and the same win percentage and rank for tonight's opponent.
- **For which models:** Fantasy Score, 3-PT Attempted, Two Pointers Attempted and Blks+Stls: the four that came out
  clearly better on 2023-24 + 2024-25 (-0.00047, -0.00033, -0.00026, -0.00020 Brier) and were all lower again on
  2025-26 + 2026-27 (-0.00024, -0.00012, -0.00013, -0.00009, none worse). Over all 25 stats: lower on 18, none worse.
- **How big:** 0.1-0.2% of each model's Brier, about the size of the absent-teammate inputs; a fifth to a tenth of
  teammate load. Expect it to matter only at the margin (fantasy and attempt lines).
- **Points: not recommended.** It was better on 2022-25 (-0.0028 CRPS) but flat in 2023-24 and slightly worse
  (+0.0006, not clear) on 2025-27.
- **What it takes:** (1) build the five columns in `features.py` from `data/team_logs.csv` for training rows, and
  for tonight's games from the same logs through last night (the opponent comes from the schedule): about an hour;
  (2) a new `WITH_STANDINGS` set for those four stats, (3) retrain those four (about 5 minutes) with models backed
  up first, (4) the pre-game replay check used for teammate load. The code that builds the columns is
  `research/candidates.py: stakes`, hand-checked against two games.
- **Risk:** a team's rank from games only up to last night is exactly what training used, so no train/serve gap;
  the one fragile piece is the opponent lookup for a game whose opponent isn't in `team_logs` yet.
- **Decision for you:** worth a one-hour change for a 0.1-0.2% gain on four stats? I'd say yes only if nothing
  larger turns up first; see the queue in PLAN.md.

## Audit: do the input groups already in the models still help? (2025-26 + 2026-27 only)

Each group removed from the stats that use it, Brier at the usual line, resampling whole nights (`research/jobs.py: ablation_audit`,
`experiments/research/audit_<group>.csv`). Positive = the model is worse without it, so the group helps.

| Group | Stats | Average without it | Clearly worse without | Clearly better without |
|---|---|---|---|---|
| Lineups | 24 | +0.00100 | 21 | 0 |
| Teammate load | 17 | +0.00072 | 16 | 0 |
| Tracking | 6 | +0.00038 | 4 | 0 |
| Hustle | 6 | +0.00031 | 4 | 0 |
| Opponent shots | 3 | +0.00030 | 3 | 0 |
| Shot profile | 10 | +0.00016 | 3 | 1 (Blks+Stls, -0.00022) |
| Absent teammates (inherit) | 17 | +0.00004 | 1 | 0 |
| Return from absence | 9 | +0.00006 | 0 | 0 |

- **No group has stopped helping.** The tracking inputs survived NBA.com's change in how it counts them (`TRAINING.md` 4h).
  Lineups are worth the most (up to +0.0024 Brier for FG Attempted); teammate load is second.
- The one exception, the shot profile in Blks+Stls, is one of about 96 comparisons, where about five would show at 95% by luck.
  Not a reason to change it. **No removal proposed.** Absent teammates and return from absence help little, but didn't hurt anywhere.

## Analysis: your real PrizePicks lines, scored strictly forward (28 nights, Nov 10 - Dec 8; `research/real_lines.py`)

Prompted by a third AI reply that said the model "loses to PrizePicks", that the 0.2489 figure is in-sample, and asked for forward
calibration, line movement and time-of-day checks. All three ran on the app's own log (24,696 graded standard lines); PrizePicks wasn't contacted.

**1. Forward calibration: the edge is real but small.** Each night's chance adjustment learned from earlier nights only, scored on the next
(25 nights after the first 3):

| | Brier |
|---|---|
| Raw model chances | 0.2523 |
| Always saying the base rate | 0.2501 |
| Adjusted (the app's shrink, learned forward) | **0.2491** |

- Adjusted minus raw: -0.0032 [-0.0044, -0.0014], better on 19 of 25 nights. Adjusted minus base rate: **-0.0010 [-0.0019, -0.0005]**,
  better on 18 of 25 nights. So the adjustment's gain holds out of sample, though it is only 0.0010 over a coin. The raw chances alone
  are worse than the base rate (+0.0022 [-0.0004, +0.0039]), which is the over-confidence the reply spotted.
- The keep it learned each night stayed steady (0.22 to 0.44; 0.30 on the first night, 0.35 on the last), near the app's 0.38.
- **Picks the app would have shown** (54.2%+ for a side, adjustment learned forward): right **55.7% of 4,062** lines, against 56.3% in the
  README (that one used an adjustment learned from the same nights). Scoring stats 54.0% of 1,556 (about break-even); non-scoring 56.8% of 2,506
  (+2.6 points over the 54.2% a 5- or 6-pick Flex needs, about 2.6 standard errors).
- Forward-adjusted chances are calibrated: said 55.3% hit 55.8% (783 lines); said 59.1% hit 57.6% (66).
- **How well the raw chance ranks lines (AUC, 0.5 = none): 0.534 overall; 0.516 on scoring stats (almost no skill); 0.546 on non-scoring.**
  The reply's other point also holds: ranking ability is weak.

**2. PrizePicks lines barely moved in the app's logs.** Of 12,402 lines checked 2+ times before the game (median 0.7 hours apart),
**151 (1.2%)** changed their number; among those checked 3+ hours apart, 82 of 1,549 (5.3%). That is a small fraction of the 27% of
sportsbook prop lines a third-party study reports moving, so almost all of the information PrizePicks uses is already in the line
when it is first posted. When lines did move they went down more than up (96 against 55, average size 1.75). Whether moves head toward the
truth can't be told from 151: the stat finished above the first line 52.7% when the line then moved up and 49.0% when it moved down, and
the last line missed by 5.88 against 5.67 for the first. The model leaned the same way as the move on 104 of 151 (69%), a small hint that it
may see some news before the line does; too few to lean on. A proper line-movement study would need lines saved on a schedule, not checks made
when you happened to look.

**3. Time before tip-off: no sign that late checks are better.** Raw chances by how long before tip the line was checked (all checks):
Brier above the base rate was +0.0043 under 1 hour, +0.0035 at 1-3h, +0.0019 at 3-6h, +0.0032 at 6-12h; AUC 0.524, 0.530, 0.535, 0.539. On
the same 1,262 lines checked both 3+ hours and under 1 hour before tip, the early check scored 0.2496 and the late one 0.2504 (late minus
early +0.0008, range -0.013 to +0.004; the model's chance moved 0.03+ on 22% of them). Late news changes the model's chance but this log
can't show it improves it; the early-versus-late difference is within noise. (Late checks are still right for avoiding a scratch; they just
don't visibly sharpen the model here.)

**What this says about "why PrizePicks wins":** nothing here confirms or rules out the reply's guesses about sportsbook feeds and analysts
(those are unverifiable from our data). What the data does show is a model with weak ranking skill (AUC 0.534) that, once shrunk, beats a
coin by a thin and statistically real margin, concentrated in non-scoring stats; lines set early and rarely changed; and no visible
benefit from later information in the model's own chances.

## Analysis: where the edge lives on real lines (stat x role x minutes x confidence; `research/edge_map.py`, `experiments/research/edge_map.csv`)

Diagnostic only, on the same 25 forward-scored nights (22,614 lines; 4,062 would have been shown). 104 group tests, corrected with
Benjamini-Hochberg at a 10% false discovery rate: **none survive.** Treat everything below as a pattern to test on later nights, not a result.
"Gain" is Brier of the forward-adjusted chance against always saying the base rate (positive = the adjusted chance is better); "shown" = picks
at 54.2%+ for a side.

- **By stat: the edge is in low-count stats, none in Points.** AUC of the raw chance: Blocked Shots 0.649, Dunks 0.642, Personal Fouls
  0.598, Offensive Rebounds 0.581, 3-PT Attempted 0.573, down to Points 0.512, Pts+Asts 0.514, FG Made 0.510, 3-PT Made 0.491 (no skill).
  Gains with ranges that exclude zero: Dunks +0.0071, Blocked Shots +0.0055, Personal Fouls +0.0042, Offensive Rebounds +0.0036,
  Free Throws Made +0.0021, Two Pointers Attempted +0.0016. Shown picks right: Blocked Shots 78% (23), Dunks 71% (51), Offensive Rebounds 70% (53),
  Personal Fouls 65% (75), Defensive Rebounds 62% (173); Points 51% (338), Pts+Asts 54%, Assists 49% (111). Why Defensive Rebounds beats Assists and
  Rebounds is not answered: Rebounds shown 57% (161), Assists 49%.
- **By role:** established starters carry it (14,645 lines, gain +0.0012 [+0.0005, +0.0026]; shown right 56.5% of 2,440). Bench regulars have none (gain
  -0.0004; shown 53.9%). Players just back from an absence (+0.0014, shown 54.0% of 502) and starting in place of a usual reserve (+0.0012, 52.7% of 224)
  are no better than established starters. No special pocket of "role" situations where the model is much better.
- **By usual minutes (before the game):** 30-35 minutes +0.0016 [+0.0012, +0.0036] (shown 58.0% of 1,418; the smallest p-value of the 104, 0.002);
  25-30 56.8% of 1,077; 35+ 53.2%; 20-25 52.7%; 15-20 50.2%. The edge sits in the middle: 25 to 35-minute players, not stars and not reserves.
- **By confidence:** monotone. Gain +0.0006 / +0.0009 / +0.0019 / +0.0029 for 50-52 / 52-54 / 54-56 / 56%+; shown 54-56%: right 55.3% (2,714), 56%+: 56.5% (1,348).
- **More against Less:** similar (shown More 56.4% of 759, Less 55.6% of 3,303).
- **Scoring against non-scoring:** non-scoring picks by role/minutes: established starters 57.4% of 1,599 (+0.0016 [+0.0010, +0.0028]), 25-30 minutes
  58.2% of 653, 30-35 minutes 58.7% of 961. Scoring picks are 50% to 55% everywhere, 54.0% overall. So **the edge is in non-scoring stats for established
  starters playing 25-35 minutes**, and the scoring-stats average hides nothing: scoring has almost none anywhere.
- **Which probability updates help** (1,262 lines checked both 3h+ and under 1h before tip): the late chance moved up 3+ points on 170 lines
  (early 41.7% -> late 47.7%, went over 47.6%: the update was right) and down 3+ on 102 (50.3% -> 42.6%, went over 54.9%: it was wrong); little
  movement on 990. Slope of the result on the update +0.21, range [-1.76, +2.12]: too few nights (10) to say whether updates carry information.
  I can't tell which kind of news (lineup confirmed, teammate out, role) drove each update from the log.

**Minutes steadiness (exploratory; suggested by another AI reply, run 2026-12-10).** Standard deviation of his minutes over his previous 10 games, divided by
the average, cut into steady (below 0.13), middling and swingy (above 0.20), the cuts being terciles of the discovery lines and now fixed. Across all minutes there is a
gradient: AUC of the raw chance 0.561 / 0.547 / 0.529 for non-scoring stats, 0.535 / 0.519 / 0.505 for scoring; shown picks right 58.7% (821) / 55.6% / 55.8% non-scoring,
56.0% (386) / 52.8% / 52.7% scoring. **Held inside the 25-35 minute band it goes away**: non-scoring steady 60.1% of 649, middling 55.9%, swingy 61.7% of 248; scoring 55.8%,
55.6%, 55.4%. So steadiness looks like a stand-in for how many minutes a player gets, not a separate factor. Registered **H4** (a null): in non-scoring stats at 25-35 minutes,
steady and swingy players' shown picks are right within 5 points of each other on later nights. Everything stays exploratory.

**Pre-registered, written 2026-12-09 before any later night was scored.** Hypotheses from this map, to be tested once on lines from nights after Dec 8
and not adjusted afterwards (`edge_map.preregistered("2026-12-09")`; judged only with enough shown picks):
- **H1:** non-scoring stats, usual minutes 25-35: shown picks right more than 54.2% (needs 500 shown picks). On the discovery nights: 58.5% of 1,614, which
  is biased upward because the group was chosen for looking good.
- **H2:** Dunks, Blocked Shots, Personal Fouls, Offensive Rebounds, Defensive Rebounds: more than 54.2% (needs 150). Discovery: 66.1% of 375, biased upward.
- **H3:** scoring stats (Points and the combos with points): no edge (at or below 54.2%). Discovery: 54.0% of 1,556.
New lines are only logged when the app is used, so the nights from Dec 9 on will fill in as you check lines.

## Result: teammate load weighted by each teammate's chance of playing (`research/expected_presence.py`, 2026-12-10)

Built as asked: a research copy of `features._expected_team_load` (it replaces the app's function for a run and puts it back; nothing in `nbaline/` is edited) that counts each rotation teammate as
P(plays) x his usual production instead of playing for sure. P(plays) = 1 minus the chance he sits: by the report's tag (Questionable, Probable, Available get their own rates) or, if he isn't on
the report, a logistic regression on whether he missed the team's last game, minutes in his last game, how many of the team's last 10 he missed, and his usual minutes. Everything was fit on the
148 days before Nov 29, so the real lines are unseen. Scored like the shrinkage test: the dry run's models, 7,013 real lines on 10 nights (Nov 29 to Dec 8), inputs built before tip-off.

| Teammate-load inputs | Brier | vs. as the app builds them (95% range over nights) | vs. shrink 0.75 | first half | second half |
|---|---|---|---|---|---|
| as now | 0.2533 | | +0.00041 [+0.00002, +0.00083] | | |
| as now x 0.75 | 0.2529 | -0.00041 [-0.00083, -0.00002] | | -0.00030 | -0.00067 |
| weighted | 0.2529 | -0.00041 [-0.00081, -0.00009] | +0.00000 [-0.00029, +0.00032] | -0.00020 | -0.00088 |
| weighted x 0.9 | 0.2527 | -0.00057 [-0.00103, -0.00015] | -0.00016 [-0.00033, +0.00009] | -0.00038 | -0.00100 |
| **weighted x 0.75** | **0.2526** | **-0.00070 [-0.00132, -0.00013]** | **-0.00028 [-0.00052, -0.00001]** | -0.00046 | -0.00123 |

- **Weighting by presence does as well as the one-line shrinkage by itself (-0.00041 each) and the two together do best (-0.0007)**, about the whole of teammate load's gain in the A/B. Both halves of the nights agree.
- **Read with care.** Five versions were scored on the same ten nights, so only the direction is solid; the extra gain of weighting on top of shrinking (-0.00028) just clears zero. Weighted x 0.75
  scores below the "real roster" oracle (0.2526 against 0.2530), which suggests part of the shrink is not about noisy inputs at all: the models probably lean on teammate load more than real lines reward
  (PrizePicks lines already price in who plays). So treat shrinkage as an estimate of "how much of the teammate-load signal is still unpriced", not just a noise fix.
- **Revised Proposal 4 (the shrink AND the weighting are now live, 2026-12-10, at Taiga's request):** the simplest change that works is the one line (multiply the seven `TMADJ_*` inputs by 0.75 at prediction time). Weighting by presence adds about 60 lines to `features.py` plus a
  small saved table of rates, and on these nights adds only a little on top of the shrinkage; I'd do the shrinkage first, check H5 on fresh nights, and consider the weighting after.
- **H5 extended (registered 2026-12-10, rates fixed as fit before Nov 29; both are now live, so the check compares weighted x 0.75 against the old inputs by switching `features.WEIGHT_BY_PRESENCE` off and `predictor.TEAM_LOAD_SHRINK` to 1.0):** on lines from nights after Dec 9, teammate load weighted x 0.75 beats as-now (primary) and beats shrink 0.75 alone (secondary).
  Rerun `research.jobs:expected_presence` with `{"cut": "2026-12-10"}` once there are 1,500+ lines and 4 nights.

## Analysis: what changes on the PrizePicks board between your snapshots (`research/board_changes.py`, 2026-12-10)

Prompted by a fifth AI reply that proposed collecting the board four times a day for a week. A schedule of automatic captures would be scraping PrizePicks, which is off limits;
the version that fits the rules is pressing the Collect bookmark yourself at set times, and the app already logs every paste. Your existing log has 59 board-sized snapshots (100+ lines), 30
comparable consecutive pairs (70%+ of the players in common) on 15 game days, usually about 30 minutes apart (median 0.5 hours). Read-only on your database.

- **PrizePicks sets its numbers early and leaves them alone.** Of 39,388 lines kept from one snapshot to the next, **145 (0.37%)** changed their number.
- **But it pulls lines for players who then don't play.** 32 players left the board **before their game's tip-off** (another 196 left after their game had started, which says nothing).
  **13 of those 32 (40.6%) did not play** (a void result or no stat), against **34 of 1,367 (2.5%)** of the players who stayed. Of all 47 non-players in these comparable games, 28% had already vanished
  from the board before tip-off. That is the one place the board reacts to news, and it points the same way as the injury analysis: the information is about who plays, not about the
  projection's size.
- **Caveats:** 32 players, 13 non-players: a large contrast on a small sample, the pairs are a self-selected set (days you pasted twice), and I can't tell a line pulled for an injury from one pulled for another reason.
  New lines for players already on the board (2,223) and new players (59) show a board that fills in during the day rather than one that is revised.
- **Proposal 5 (small, not applied):** when you paste a newer board for the same day, Best lines would flag players who were on your earlier paste and have disappeared ("Left the board: 41% of
  players who did before tip-off didn't play"). One comparison between two stored snapshots, no new data collection. A further step, treating a vanished player as probably out in the teammate-load
  estimate, would use the PrizePicks board as an input about who plays (not a line value); that is your call given the no-betting-lines rule.
- **The reply's other asks:** closing against opening accuracy and movement predicting outcomes need many more moved lines than the 145 here; collecting for a week by hand (2-3 presses of Collect a day) would add
  some, but at a 0.4% move rate, a week yields only a few hundred.

## Analysis: shrinking the pre-game teammate-load inputs, and who sits without being flagged (2026-12-10)

**Shrinkage works on real lines (`research/retest_team_load.py: tm_attenuation`).** The dry run's models scored 7,013 of your real lines with the seven teammate-load inputs
multiplied by a scale (1.0 = as the app builds them). Same models, same lines, only the scale differs. Brier minus scale 1.0, 95% range over whole nights, then each half of the nights:

| Scale | Brier | Difference from 1.0 | First half | Second half |
|---|---|---|---|---|
| 0 (no teammate load) | 0.2528 | -0.00053 [-0.00194, +0.00072] | -0.00004 | -0.00163 |
| 0.5 | 0.2525 | -0.00084 [-0.00164, +0.00006] | -0.00065 | -0.00127 |
| **0.75** | 0.2529 | **-0.00041 [-0.00087, -0.00002]** | -0.00030 | -0.00067 |
| 0.9 | 0.2531 | -0.00022 [-0.00043, -0.00003] | -0.00018 | -0.00030 |
| 1.0 (as now) | 0.2533 | 0 | | |
| 1.1 | 0.2535 | +0.00019 [-0.00007, +0.00033] | +0.00020 | +0.00016 |

Trusting the estimate less is what you'd expect for inputs that are noisy at prediction time but exact in training. A scale of 0.75 recovers about the whole of the teammate-load gain the
A/B found (-0.0007) with a range that excludes zero and both halves agreeing; 0.5 does better still, but the scale was picked from six values on these same 10 nights, so only the direction is
solid. **H5 (pre-registered 2026-12-10):** on lines from nights after Dec 9, the models with the teammate-load inputs at 0.75 score better than at 1.0.
**Proposal 4: APPLIED 2026-12-10 at Taiga's request** (`predictor.TEAM_LOAD_SHRINK = 0.75`, multiplies the seven `TMADJ_*` inputs when predicting, never in training; no retrain; set it to 1.0 to turn it off). H5 is now the
confirmation on fresh nights, run with the research scripts, which set the constant to 1.0 and apply their own scales.

**Who sits without being on the report (`research/unreported_absences.py`).** 148 days, 2,187 team-nights; the report used is the last one saved at least 30 minutes before tip-off, and
team-nights that hadn't submitted their list are left out. 19,194 rotation player-games (usual minutes 15+) not flagged Out or Doubtful:

- **Chance of sitting by what the report said:** Questionable **43.5%** (508), Probable 4.9% (225), Available 2.9% (1,066), **not on the report 4.7% (819 of 17,395)**.
- **Among players not on the report, what predicts a sit** (all known before tip-off): minutes in his last game under 15: **23.2%** sat (1,937); 36+: 0.9%. Missed 3 or more of the team's last 10:
  12.8% (3,917); played all ten: 1.2% (8,176). Usual minutes 15-22: 10.5% (5,751); 30+: 0.95% (4,529). **Back-to-back, late season, and how many teammates are already out: no relationship**
  (4.3%, 4.8%, 4.6-5.4%).
- A logistic model on those facts gets AUC 0.875 (5-fold by date; range 0.864 to 0.888). **Read that with care:** it mostly says "players who were recently out or barely playing are more likely
  to be out again", and I haven't yet removed players who were traded away, waived or sent to the G League (they still appear on the team's recent roster and "sit"), so some of it is an artifact.
- **Rules don't work, probabilities might.** Assuming a player is out if he missed the team's last game is wrong 69% of the time (1,202 players; 31% sat; it catches 46% of the unflagged sits). If he also
  played under 15 minutes in the last game he played: 50% sat, catching 27%. "Out" is the wrong call for those players, but their 31% to 50% chance of sitting is real information, and it is
  what the app ignores today when a report exists (it assumes everyone unlisted plays; its guess for missing reports uses a stricter rule, `GUESS_OUT_AFTER`).
- **Next, not yet done:** weight each unlisted teammate by his chance of playing (one minus the rates above) when computing teammate load, instead of counting him as playing, and score that against 0.75 shrinkage on the
  same lines. Rates would be fit on days before Nov 29 so the real lines stay unseen. That is a change to `features.py`, so a research copy first.

## Analysis: what not knowing who plays costs (teammate load, 6,944 real lines, Nov 29-Dec 8)

The same trained model scored each graded line twice: with the teammate-load inputs as the app builds them before tip-off,
and with those columns replaced by the real ones from the box score (`research/retest_team_load.py: tm_mismatch`).

- **The estimates are accurate:** correlation with the real values 0.964-0.978 for all seven inputs; the chance of More moves
  by 0.004 on average (0.026 at the 95th percentile) between the two.
- **They still cost accuracy:** Brier 0.2536 with the pre-game inputs against 0.2530 with the real ones, +0.00058
  [+0.00008, +0.00121]. That is the price of not knowing exactly who plays: late scratches, Questionable players, minutes
  limits. It's about the size of teammate load's whole gain in the A/B (-0.0007 averaged over the 17 stats; -0.0016
  at best), which uses true teammates.
- **What it means:** on real lines at tip-off, expect teammate load to be about neutral to slightly positive (the
  A/B gain less this cost), which fits the dry run (+0.0008, [-0.0012, +0.0018]). It is not harmful, and it is not the
  large gain the A/B alone suggests. The same applies to every roster-based input (absent teammates, lineups). **The
  Dec 16 re-test will probably come out inconclusive.**
- **Where the gain is:** knowing who plays. Checking near tip-off (posted lineups), and Proposal 2 below (both cases for
  a Questionable teammate), are what recover it.

## Analysis: how reliable the injury report's tags are (150 game days, Dec 25, 2025 to Dec 8, 2026; corrected 2026-12-10)

**Correction.** The first version of this (50 days) matched names exactly, so players with accents (Jokic, Porzingis, Nurkic) were counted as
"didn't play" (302 of 5,656 rows). Redone with accents and punctuation stripped, on 150 game days: the 50 saved since Oct 20 plus 100 more I
downloaded on 2026-12-09, with your OK, before the NBA deletes them (Dec 25, 2025 to Apr 12, 2026; `research/backfill_injuries.py`, 610 reports,
no errors). Rotation means he averaged 15+ minutes over his previous 10 games. Tag = the last report saved that day.

| Tag | Rotation players | Played | When he played, minutes vs usual |
|---|---|---|---|
| Out | 6,404 | 0.0% | |
| Doubtful | 87 | 0.0% | |
| **Questionable** | **379** | **55.7%** (SE 2.6) | 91% |
| Probable | 150 | **96.0%** | 101% |
| Available | 1,474 | 95.6% | 96% |

(The first version said Questionable 52.7%, Probable 81%, Available 93%, Doubtful 4.5%. Not rotation players: Questionable 22%, Available 51%.)

- **Questionable players listed for an injury or illness play 57% (n=356); for a G League assignment 12% (n=16).**
- **The tag resolves toward tip-off.** Of 1,785 rotation players first tagged Questionable on the day's first report: by 5 PM, 59% were still Questionable
  (58% of them played), 20% had become Available or Probable (95-98% played), 20% Out or Doubtful (0%). Overall 53.3% of first-report Questionable players
  played. Of those still Questionable on the last report, 56% played.
- **Doubtful** first-listed: 207 of 285 became Out, and 2.1% played overall.
- **Repeated listings tell you little.** Last-report Questionable, first time listed: 54.7% played (n=316); second game in a row 58.5% (53); third or more 70%
  (10, too few). Those who played their previous listed game play 50% (123); those who missed it 61% (226). The hour of the first report that listed him
  doesn't matter (49-55%).

## Analysis: what the roster estimate costs, and where (teammate-load inputs on 6,944 real lines, Nov 29 - Dec 8)

The +0.0006 Brier from estimating who plays (above) comes almost entirely from rotation players who sat without being flagged:

| Team that night | Lines | Cost | Share of the cost |
|---|---|---|---|
| Every absent rotation player was listed Out or Doubtful | 44% | +0.00002 | 1% |
| **A rotation player sat who was not on the report at all** (late scratch, coach's decision, rest) | 21% | **+0.00162** [+0.00053, +0.00190] | **58%** |
| A rotation player sat who was listed Questionable, Probable or Available | 2% | +0.00237 (range -0.002 to +0.008) | 9% |
| No rotation player sat | 33% | +0.00056 [+0.00001, +0.00219] | 32% |

- Of the 122 rotation players who sat on those nights: 97 were listed Out, **23 weren't on the report at all**, 2 were listed Available, and **none were still Questionable by
  tip-off** (those had resolved).
- So at tip-off the roster-estimate cost is about unflagged absences, not Questionable players. The 33% with nobody absent still cost +0.00056, so some of it
  has another source I haven't found.

**Proposal 2 revisited: show both cases for a Questionable teammate. Smaller than I said.** It still helps when a line is checked earlier in the day (about
59% of first-report Questionable players are still Questionable at 5 PM, and they play 58%). At tip-off, with the report and posted lineups, the Questionable
players have mostly resolved, so on the nights measured it would have changed nothing. The costly cases are rotation players absent without a flag; the
app can't see those coming from the report, only from posted inactives (about 30 minutes before tip-off).

## Analysis: how same-game picks move together (not a model change)

Priced as independent, an entry's odds ignore that teammates share a game. Measured on 2022-23 to 2026-27 box scores for
players with 20+ minutes (results against their usual, scaled by their spread; `research/correlation.py`):

- **Correlations are tiny.** Every pair of stats, for teammates or opponents, is between -0.013 and +0.064. On average
  teammates +0.0175 and opponents +0.004. Same stat, teammates: Points -0.013 (they split the shots), Rebounds +0.003,
  Assists -0.002, Threes -0.001, PRA +0.026. Opponents: Points +0.021 (a fast game lifts both), Rebounds +0.017.
- **The largest:** a teammate's Assists with another's Points +0.064 and Threes +0.054, and PRA with Assists +0.051
  (a pass becomes a basket). Two such picks (each 60%) both hit 2.7% more often than independence says.
- **What it does to entries:** for two picks, nothing (2-pick Power at 60% each: 1.0828 to 1.0833 per $1); for 6-pick
  Flex with every pick in one game, half from each team, +4% at best (1.672 to 1.741 at 60% each, 2.484 to 2.598 at 65%).
  Spread over several games, the effect shrinks to nothing.
- **Verdict:** the independent pricing in `payouts.hit_distribution` is accurate to within about 1% for ordinary lineups.
  No change recommended. If anything, stacking teammates' Assists and Points picks is very slightly favorable, far
  below the model's own uncertainty on each pick. Data: `experiments/research/pick_correlation_pairs.csv` and `_entries.csv`.

## Results

| Idea | Test | Result |
|---|---|---|
| Neural-net blend (70% XGBoost + 30% net) on the stat models | Screen: 8 stats, 2024-25, Brier at his usual line | Failed. Lower on 4 of 8 stats (needed 5); average change -0.00002. Only Turnovers is clearly better (-0.0004), and 1 in 8 by luck is expected. Rebounds, 3-PT Made and 3-PT Attempted leaned worse (+0.0002 to +0.0003, not clear). Not tested further. |
| Tree settings per stat (5 variants of the settings tuned for Points) | Screen: 8 stats, 2024-25 | Failed, all five. Deeper trees were clearly worse (higher on all 8 stats, 4 clearly). Shallower, a higher minimum leaf size, fewer columns per tree and a slower learning rate were lower on only 3-4 of 8 stats, average within 0.00003 of the current settings. The settings from Points tuning are already at a flat optimum for the stats. |
| Training window: only 2020-21 on, or recent seasons weighted more (half-life 4 seasons) | Screen: 8 stats, 2024-25 | Failed, both. Lower on 1 of 8 stats each; 2020-onward worse on average (+0.00028, 4 stats clearly worse), recency weighting +0.00016 (1 clearly worse). More past seasons helps the stats, as it does Points. |
| Recent form, three more ways (faster average, median of last 10, trend over last 10), for minutes and each stat | Screen: 8 stats, 2024-25; full: all 25 stats, 2023-24 + 2024-25; check: the two winners on 2025-27 | No meaningful effect. Screen: average -0.00004 (5 of 8 lower). Full test: average +0.00000, lower on 12 of 25; 2 stats clearly better (2-pt and 3-pt attempts, -0.0002), 1 clearly worse (Pts+Rebs, +0.0002): what luck gives over 25 tests. On 2025-27 the two winners were -0.00008 and -0.00002, not clear. The models' existing last-3/5/10/20/40, weighted averages and spread already carry what these add. Not proposed. |
| Experience: games and seasons he has played in our data (2017-18 on), with players already in the league in 2017-18 flagged as veterans | Screen: 8 stats, 2024-25; full: all 25 stats, 2023-24 + 2024-25 | No help, slightly worse. Screen: -0.00003 (5 of 8 lower). Full test: average +0.00005, lower on 6 of 25, none clearly better, 5 clearly worse (free throws attempted and made most, +0.0003 to +0.0004). Not proposed. |
| Season standings: games played, win percentage and rank among the 30 teams for his team and tonight's opponent (before tonight's date) | Screen: 8 stats, 2024-25; full: all 25 stats, 2023-24 + 2024-25 | Passed the full test: average -0.00008, lower on 18 of 25, 4 clearly better (Fantasy Score -0.00047, 3-PT Attempted -0.00033, Two Pointers Attempted -0.00026, Blks+Stls -0.00020) and none worse; luck would give about one better and one worse. Effects are small (about 0.1-0.2% of Brier), comparable to the absent-teammate inputs. On 2025-26 + 2026-27 the four were all lower (-0.00009 to -0.00024) and none worse (not clear individually). Points: 2022-25 CRPS -0.0028 [-0.0044, -0.0012] (2022 -0.0025, 2023 +0.0000, 2024 -0.0060), but 2025-27 +0.0006 [-0.0018, +0.0031] (leaning worse), so no Points proposal. See Proposal 1. |
| League scoring level: the average team's points, shots, threes, free throws, turnovers and possessions over the previous 14 and 45 days, and the 45-day level against the previous 365 days | Screen: 8 stats, 2024-25 | Failed, clearly worse. All 18 columns: average +0.00042, 0 of 8 lower, 5 clearly worse (PRA +0.00098, FG attempted +0.00089). Drift columns only (45 days against 365): average +0.00010, 1 of 8 lower. The league's level is a fingerprint of the season, so the trees learn that season's quirks. The real problem it targeted is the Points overshoot this season (the league's points per team game fell 115.7 to 113.4); an input won't fix it. A possible fix, not built: predict each stat as a share of the league's recent level. |
| Playoff-race standings: conference rank, games behind the 1st, 6th and 10th seed, games left, and the opponent's conference rank and games behind the 6th seed | Screen: 8 stats, 2024-25; full: all 25 stats, 2023-24 + 2024-25 | Passed, but no better than plain standings. Average -0.00006, lower on 15 of 25, 4 clearly better (Fantasy Score -0.00050, 3-PT Attempted -0.00030, Two Pointers Attempted -0.00023, FG Attempted -0.00020), none worse. Within 0.00003 of the plain standings on every one of those, and weaker on Blks+Stls; Proposal 1 stays with plain standings. |
| Opponent load: the opposing rotation's usual minutes, points, rebounds, assists, blocks and steals on the floor tonight against its recent average (teammate load's method turned on the opponent) | Screen: 8 stats, 2024-25 | Failed. Average +0.00004, lower on 3 of 8, Assists clearly worse (+0.00020). Not tested further. |
| Foul trouble: share of his last 20 games with 5+ and with 6 fouls, and his average over the last 5 | Screen: 8 stats, 2024-25; full: all 25 stats, 2023-24 + 2024-25 | No effect. Screen -0.00004 (7 of 8 lower, none clear). Full test: average +0.00000, lower on 9 of 25, 1 clearly better (Two Pointers Attempted -0.00015), 1 clearly worse (Blocked Shots +0.00015): luck. Not proposed. |
| Teammate load on your real graded lines (dry run of the Dec 16 re-test): models with and without it, both trained before Nov 29, scored on 7,013 standard lines Nov 29-Dec 8 with inputs built before tip-off | Brier on real lines, 95% range by player-night | Inconclusive, leaning slightly the wrong way. With 0.2533, without 0.2526: +0.0008 [-0.0012, +0.0018]; better on 5 of 10 nights. Points -0.0005 (731 lines); the 17 stat models +0.0009 (6,282 lines). By stat, the shot-attempt stats and assists were worse here (+0.0014 to +0.0040) though they were the clearest gains in the A/B, and each stat's range is about +/-0.003. 10 nights can't separate an effect of 0.0008; the A/B (80,000+ games per season, true teammates) remains the stronger evidence. Not a reason to roll back; not a confirmation. The paired test of the pre-game inputs follows (`tm_mismatch`). |
