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
    center_receipts = sorted((ROOT / "multirow").glob("centers-????-??-??.json"))
    if not receipts and not center_receipts:
        time.sleep(25)
        continue
    last_capture = max(
        date.fromisoformat(f.stem[-10:]) for f in receipts[-1:] + center_receipts[-1:]
    )
    last_book = date.fromisoformat(receipts[-1].stem[-10:]) if receipts else None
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
        if last_book and end <= last_book + timedelta(days=2):
            with (ROOT / "forward-score.txt").open("w") as f:
                subprocess.run(
                    [sys.executable, str(HERE / "score.py"), "--forward"],
                    stdout=f,
                    stderr=f,
                )
    time.sleep(25)
