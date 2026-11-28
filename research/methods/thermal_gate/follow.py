"""Fetch each settled day's curves once after local release, and score prospective captures."""

import subprocess, time, sys
from candidate import ROOT, db
from frozen import HERE
from datetime import date, timedelta

start = date(2025, 5, 12)
while True:
    with db() as c:
        r = c.execute(
            "select max(substr(json_extract(data,'$.orders[0].delivery_utc'),1,10)) from results where complete=1"
        ).fetchone()[0]
    if not r:
        time.sleep(30)
        continue
    receipts = sorted(ROOT.glob("forward-????-??-??.json"))
    if not receipts:
        time.sleep(25)
        continue
    last_capture = date.fromisoformat(receipts[-1].stem.removeprefix("forward-"))
    end = min(date.fromisoformat(r), last_capture) + timedelta(days=1)
    if start < end:
        subprocess.run(
            [sys.executable, str(HERE / "feeds.py"), "curves", str(start), str(end)],
            check=True,
        )
        if all(
            list(ROOT.glob(f"curves-{start + timedelta(days=i)}-*.parquet"))
            for i in range((end - start).days)
        ):
            start = end
        if list(ROOT.glob("forward-*.json")):
            with (ROOT / "forward-score.txt").open("w") as f:
                subprocess.run(
                    [sys.executable, str(HERE / "score.py"), "--forward"],
                    stdout=f,
                    stderr=f,
                )
    time.sleep(25)
