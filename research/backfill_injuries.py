"""Save the official NBA injury reports for game days the NBA hasn't deleted yet (Dec 25, 2025 to Apr 12, 2026).

The NBA keeps about a year of reports on its file server and deletes older ones day by day (nbaline/injuries.py). This
fetches a few reports per game day, one at a time with a pause, parses each with the app's own parser and saves it into
data/injury_reports/<date>.json in the app's own format (the PDF is thrown away), so the statuses before games in that part of
2025-26 are kept for good: pre-game statuses to set against who actually played. Run on 2026-12-09 with the user's OK.

    python -m research.harness launch backfill_injuries research.jobs:backfill_injury_reports

It skips reports already saved, so it can be run again. It stops on 8 errors (not counting the 403s the server gives for a report that
doesn't exist) or after `cap` requests."""
import time
from datetime import datetime

import pandas as pd
import requests

from nbaline import injuries as I
from nbaline.paths import DATA

TIMES = ("11:00", "13:00", "15:00", "17:00", "18:00", "19:00")   # US Eastern: morning, midday, and the hours before most tip-offs


def run(start: str = "2025-12-25", end: str = "2026-04-12", times: tuple = TIMES, pause: float = 0.4, cap: int = 800):
    logs = pd.read_csv(DATA / "team_logs.csv", usecols=["SEASON_ID", "GAME_DATE"])
    days = sorted(d for d in set(logs.loc[logs["SEASON_ID"] == 22025, "GAME_DATE"]) if start <= d <= end)
    print(f"{len(days)} game days from {days[0]} to {days[-1]}, {len(times)} reports each", flush=True)
    saved = missing = errors = parse_failures = requests_made = 0
    for day in days:
        got = []
        for hhmm in times:
            t = datetime.strptime(f"{day} {hhmm}", "%Y-%m-%d %H:%M")
            if I.saved_reports(t.date()).get(hhmm):
                got.append(hhmm)
                continue
            if requests_made >= cap:
                print(f"stopped at the cap of {cap} requests", flush=True)
                return _summary(saved, missing, errors, parse_failures)
            requests_made += 1
            try:
                r = requests.get(I.report_url(t), headers=I.HEADERS, timeout=20)
            except requests.RequestException as e:
                errors += 1
                print(f"  {day} {hhmm}: {type(e).__name__}", flush=True)
            else:
                if r.status_code == 200 and r.content[:4] == b"%PDF":
                    try:
                        I._save(t, *I._parse_pdf(r.content))
                        saved += 1
                        got.append(hhmm)
                    except Exception as e:   # a report in a layout the parser doesn't know: skip it
                        parse_failures += 1
                        print(f"  {day} {hhmm}: couldn't parse ({type(e).__name__}: {str(e)[:60]})", flush=True)
                elif r.status_code in (403, 404):
                    missing += 1
                else:
                    errors += 1
                    print(f"  {day} {hhmm}: HTTP {r.status_code}", flush=True)
            if errors >= 8:
                print("stopped: 8 errors", flush=True)
                return _summary(saved, missing, errors, parse_failures)
            time.sleep(pause)
        print(f"{day}: have {len(got)} of {len(times)} ({', '.join(got)})", flush=True)
    return _summary(saved, missing, errors, parse_failures)


def _summary(saved: int, missing: int, errors: int, parse_failures: int):
    print(f"\nsaved {saved} reports, {missing} not on the server, {errors} errors, {parse_failures} couldn't be parsed", flush=True)
