# Brief for another AI: ideas to improve an NBA player-stat model

Paste everything below this line into ChatGPT or Gemini (or attach this file and paste only the PROMPT section).

---

## PROMPT

You are an experienced sports-analytics and machine-learning researcher. I built a personal tool that predicts NBA player
stat lines for PrizePicks "More/Less" lines, and I've spent weeks testing ways to improve it. Below is a full brief: what
the system does, my constraints, how I test, everything I've tried (what worked, what failed, with numbers), what I've
measured, and the open problems. Please do the following, in this order:

1. **Challenge my method.** Tell me what's wrong or risky in how I test and decide (leaks, multiple comparisons, the
   population I evaluate on, how I turn tests into decisions). Be specific.
2. **Propose NEW ideas for model inputs.** Not variations of the failed list below. Rank them by expected gain per unit of
   effort. For each one give: the information it adds and why my models don't already have it; the exact definition (formula,
   window, and how it uses only games before the game being predicted); a **free** data source I can get **without bypassing
   bot protection**, and where it lives; which stats it should help; the test you'd run; what result would convince you; and
   a guess at the size of the gain.
3. **Propose ideas that are not inputs:** modeling approach, how to handle not knowing exactly who plays, how to combine my
   model with the fact that the lines are sharp, how to select picks or build entries, evaluation design.
4. **Flag anything that breaks my constraints**, and say where you're guessing. Don't invent data sources, endpoints, datasets
   or results. If you're unsure a source exists or is free, say so.

I would rather get 5 well-defined, testable ideas than 30 vague ones. Don't repeat anything in the "already tried" lists. If
you think one of them was tested badly, say why and how you'd retest it.

---

## 1. What the system does

A local tool (Python, XGBoost, a small scikit-learn neural net) that, for tonight's NBA games, predicts the distribution of
each player's stat and gives the chance of More/Less than a given line. PrizePicks offers about 26 stats per player: Points,
Rebounds, Assists, 3-PT Made, Steals, Blocks, Turnovers, Pts+Rebs+Asts and the other combos, Fantasy Score, FG
Made/Attempted, 2-pt and 3-pt attempts/made, free throws made/attempted, offensive/defensive rebounds, personal fouls,
Blks+Stls, Dunks, and Double/Triple Doubles. It's December 2026 and the 2026-27 season is in progress.

- **Points model:** 70% XGBoost (Poisson objective) + 30% neural net, plus a second model that predicts how volatile that
  player-game is (to turn a projection into a distribution). About 59 inputs.
- **The other 25 stats:** one XGBoost per stat, with either a negative-binomial count distribution or a volatility model
  for the spread; yes/no stats (double and triple doubles) predict a chance directly. Each stat has its own input list.
- **Training data:** NBA.com box scores 2017-18 to Dec 2026 (183,142 player-games, ~550 columns), daily starting lineups and
  inactive lists (2023-24 on), player tracking (2017-18 on), shot charts by zone (2017-18 on), hustle stats, the official
  NBA injury report PDFs (only since Oct 2026), the schedule, and team logs.
- **At prediction time** (about 30 minutes before tip-off for best results) it builds the same inputs from the injury
  report, the posted lineups (starters and inactives), and the schedule.

## 2. Constraints (please respect them)

- **Free data only.** No paid APIs.
- **No betting lines or sportsbook odds as model inputs** (I haven't used the PrizePicks line as an input either).
- **Don't scrape PrizePicks. Don't bypass NBA.com's bot protection** (it blocks heavy automated use of stats.nba.com; the
  project uses a few polite endpoints and static files).
- One person, one laptop (16 GB RAM, RTX 3060 with 6 GB). Everything must retrain in about 20 minutes.
- Code should stay readable. A change should be explainable.

## 3. How I test (and the rules I decide by)

- **Walk-forward by season:** train on all seasons before S, test on S. For the stat models I decide on 2023-24 and
  2024-25, then require "not clearly worse" on 2025-26 and 2026-27 so far. Points has tuning folds 2022-23 to 2024-25 and
  holdout 2025-26 and 2026-27.
- **Metric:** Points uses CRPS and MAE. The other stats use **Brier score of More/Less at the player's "usual line"**
  (floor of his recent-weighted average + 0.5), because I have no historical sportsbook lines.
- **Is it real:** a 95% interval from resampling whole game nights (players in one game share luck). A gain counts if the
  interval excludes zero.
- **Rule for adopting an input group:** better on the deciding seasons, and not clearly worse on the later ones.
- **Screens first:** a cheap one-season, 8-stat screen (adopt to the full test only if average Brier change < 0, at least 5
  of 8 lower, none clearly worse), then all 25 stats on two seasons. About one stat in 20 looks "better" by luck.
- **Caveat I found late:** these A/B tests use each game's box score to know who actually played. At prediction time the
  app only has the injury report and lineups. That mismatch costs accuracy (section 7).

## 4. Where the models stand

- Points on a season it never saw: misses by 4.79 points on average (2025-26) against 5.00 for a recent-weighted average of
  his last games. This season so far: 4.72. Calibrated.
- The 25 other stats beat a no-model baseline on 2025-26, by small amounts: 0.0002 to 0.0145 Brier.
- **Against real PrizePicks lines it has very little edge.** Over 24,696 graded standard lines (Nov 10-Dec 8, 2026, one per
  player/stat/night, taken before the game started): the model's raw More chance averaged 46.3% and More hit 49.1%.
  Reliability by its stated More chance:

  | Said (More) | Hit | Lines |
  |---|---|---|
  | 35.3% | 44.5% | 5,154 |
  | 42.7% | 48.3% | 5,629 |
  | 47.5% | 49.9% | 6,253 |
  | 52.3% | 51.1% | 4,405 |
  | 57.2% | 52.6% | 2,074 |
  | 64.4% | 55.5% | 1,181 |

  Raw Brier 0.2524 against 0.2499 for always saying the base rate: worse than a coin. So the app shrinks every standard
  line toward 50% ("keep" about 0.38 of the lean: a 70% lean shows as 58%), which brings Brier to about 0.2489.
- Picks the app shows after the shrink (54.2%+ for a side) were right about 56% of the time over ~3,000 lines (the shrink
  was learned from the same nights, so expect a little less). Break-even is 54.2% per pick for a 5- or 6-pick Flex.
  By stat: best Defensive Rebounds and Pts+Rebs+Asts (60%), 3-PT Attempted and Two Pointers Made (59%); weakest Assists
  (50%), Rebounds (51%), Fantasy Score (52%). On scoring stats (Points and the combos with Points) it has almost no edge
  (50.3% More, 51.6% Less); on non-scoring stats it's 54.4% / 53.2%.
- **Goblins and Demons** (alternate lines, More only; Goblins easier than standard, Demons harder) are already well
  calibrated without any shrink: 8,551 Demon lines said 25.3%, hit 25.5%; 10,848 Goblin lines said 59.0%, hit 60.2%.
- Per-stat or per-group shrink, a More/Less shift per stat, and similar calibration ideas looked good on the first
  two weeks of lines and failed on the next nine nights (all closed).

## 5. What helped (and how much)

| Input group | Result |
|---|---|
| Starting lineups and inactive lists (role tonight, who's inactive) | Points CRPS 3.4885 to 3.4662 on 2025-26 (-0.0223); used by 24 of the 25 other stats; the biggest single gain |
| Return from an absence (games since returning, minutes before/since, how long out) | Points -0.0028 CRPS; scoring combos |
| Teammate load: tonight's rotation teammates' usual minutes/shots/points/rebounds/assists/threes/possessions vs the rotation his averages came from (also sees a star coming back) | 16 stat models better in both periods, none worse; Points -0.0176 tune, -0.0087 holdout CRPS (using the true roster) |
| Absent teammates' usual production, split among those left | 17 stats, small (-0.0003 to -0.0006 Brier) |
| Player tracking (rebound chances, touches, drives; measured against the league each night because NBA.com changed how it counts) | 6 stats |
| Shot profile (zones, shot-making luck) | 10 stats, shot-volume and free-throw stats most |
| Hustle (deflections, contested shots, box outs) | 5 stats |
| Opponent shot profile x his zones | 3 stats (threes, FG attempts) |
| Season standings (record and rank for his team and tonight's opponent) | **just found, not yet in the models**: 4 stats, 0.1-0.2% of Brier; not Points |

The pattern: inputs that tell the model **something it couldn't see about tonight's roster and role** worked best. Inputs
that re-describe how a player scores did nothing for Points.

## 6. Already tried and failed (please don't repeat)

Numbers are Brier or CRPS changes; negative would mean better. "No clear" = the 95% interval includes zero.

- **Analyst-style inputs** (minutes in close games, per-player splits without absent teammates, what each defense allows per
  100 possessions): no clear gain for Points; "what the opponent allows" was worse (+0.0019 CRPS). Helped a few non-Points
  stats directly tied to them (assists, turnovers, free throws).
- **Expected margin and blowout chance** (fit from both teams' ratings, rest, absences): no gain anywhere.
- **Model changes:** recency weighting of seasons (worse); training only on 2020-21 on (worse, 4 of 8 stats
  clearly); a neural-net blend for the 25 stats (better on 4 of 8, one clearly: luck; the blend does help Points);
  five XGBoost setting variants per stat (deeper clearly worse; others within 0.00003); the tuned Points settings are at a
  flat optimum for the stats too; minutes-first-then-rates stacking (no clearer on lines).
- **Recent form three more ways** (a faster-forgetting average, median of last 10, trend of last 10): average +0.00000
  over 25 stats; the models already have his last 3/5/10/20/40, two weighted averages and the spread.
- **Experience** (games and seasons in our data): slightly worse (+0.00005; free throws clearly worse).
- **League scoring level** (14/45/365-day league averages of points, shots, threes, free throws, turnovers, possessions):
  clearly worse (+0.0004, 0 of 8 stats better), and drift-only (45-day vs 365-day) also no good. The levels fingerprint each
  season and the trees learn that season's quirks. (This season the league's points per team game fell from 115.7 to 113.4;
  Points projections run about 0.3 high. Not fixed.)
- **Richer standings** (conference rank, games behind the 1st/6th/10th seed): no better than plain standings.
- **Opponent load** (teammate load applied to the opposing rotation): no gain.
- **Foul trouble** (share of last 20 games with 5+/6 fouls, last-5 average): no effect.
- **Opponent and matchup inputs** (29 of them: what the opponent allows by position, its rebounding, turnover and foul rates,
  its absences, his record against it, who-guards-whom tracking data): only the opponent's defensive-rebound effect helped,
  and not on 2026-27.
- **Schedule, travel, referees:** 27 travel and fatigue inputs (distance, time zones, altitude, road trips, rest hours,
  tip time): all under 0.0005 Brier. Referee crews for 2025-27: 1 of 18 tests better, chance level.
- **Distribution shape:** count distributions are well calibrated on unseen seasons (each tenth of outcomes lands 9.3-10.4%);
  making the model less sure only where it's shakier (minutes swings, role changes) tied the single shrink.
- **Calibration on real lines:** a keep per stat or stat group, a More/Less shift per stat, home/away, fading the most-picked
  trending lines, line-vs-average gaps: all failed on fresh nights.
- **Spread correction for free throws attempted** (real lines show it off in opposite directions on Goblins +9 points and
  Demons -7): a spread factor does nothing; the line seems to carry information the model lacks.
- **Input audit:** every group above still helps on 2025-26 and 2026-27 (removing lineups is clearly worse for 21 of 24
  stats, teammate load 16 of 17, tracking 4 of 6, hustle 4 of 6, opponent shots 3 of 3, shot profile 3 of 10).

## 7. Things I measured (not inputs)

- **Not knowing who plays costs about as much as teammate load gains.** Same trained model on 6,944 real lines at tip-off,
  with the teammate-load inputs as the app estimates them vs the real values from the box score: they correlate 0.96-0.98,
  but Brier is 0.2536 with the estimates vs 0.2530 with the truth (+0.0006, 95% range +0.0001 to +0.0012), about the size of
  the input's whole gain. On real lines it is about neutral.
- **Injury report tags are unreliable.** Over 50 days (Oct 20-Dec 8), among rotation players (15+ minutes): Out played 0%;
  Doubtful 4.5%; **Questionable 52.7% (313 players)**; Probable 81%; Available 93%. Listed for a G League assignment, a
  Questionable player plays 22%. A tag changes between the day's first and last report for 15% of rotation players.
  The app treats Questionable as playing.
- **Same-game picks barely move together** (residuals vs usual, scaled by spread, 20+ minute players, 2022-26): teammates
  +0.0175 on average, opponents +0.004, largest single pair 0.064 (a teammate's assists with another's points). Pricing a
  lineup as independent picks is accurate to about 1%.
- **Tests on real graded lines have little power:** 7,013 lines over 10 nights give a 95% range of about +/-0.0015 Brier
  around a difference, so effects of 0.0007 can't be separated. A lot of the work is judging changes that small.

## 8. Open problems I'd most like help with

1. **Handling uncertainty about who plays** when the inputs depend on it (late scratches, Questionable players, minutes
   limits). Train on noisy rosters? Mix predictions across scenarios? What would you do, given I only have the injury report
   since Oct 2026 and lineups since 2023-24?
2. **Where could a model beat sharp lines at all?** Points and the scoring combos show almost no edge, while rebounds-type and
   shot-volume stats do slightly. Which categories of information are lines slowest to price (late news, role changes,
   unusual game contexts, new players)?
3. **New information, not new transforms of the same box scores.** Everything computable from the box scores, tracking, shot
   charts, hustle, lineups, schedule and the injury report is already used. Is there other free, accessible data that
   would carry new information (and that I can get without bypassing bot protection)?
4. **Evaluation:** a better way to decide between tiny effects with only a few thousand real lines, and a better way to
   test against real lines when I have no historical lines before Nov 2026.
5. **The league-level drift** (this season scoring is down 2%): a way to let the models adapt that doesn't fingerprint
   seasons (predict each stat as a share of the league's recent level?).
