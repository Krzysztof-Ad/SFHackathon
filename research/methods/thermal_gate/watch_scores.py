"""Refresh one paper study's local score files whenever a complete released curve file appears."""

import argparse
from pathlib import Path
import subprocess
import sys
import time

from frozen import DATA, HERE

STATE = Path.home() / ".local/state/sfhackathon/research"


def jobs(study, last_day):
    """Return the selected local graders, their summary destinations and the latest eligible delivery day."""
    return {
        "v52": [(["v52_watch.py", "grade"], DATA / "v52")],
        "capped": [
            (["capped_score.py"], STATE / "v5-capped-native"),
            (["green_gate.py", "grade"], STATE / "renewable-shortfall-gate"),
        ],
        "dose": [
            (
                ["dose.py", "grade", "--start", "2025-09-30", "--end", last_day],
                STATE / "v5-native-dose",
            )
        ],
        "pv": [(["solar_tail_watch.py", "grade"], DATA / "morning-pv-tail")],
    }[study]


def refresh(study, day):
    """Grade each study's published curves and atomically replace the human-readable summary after success."""
    for (name, *args), folder in jobs(study, day):
        result = subprocess.run(
            [sys.executable, HERE / name, *args],
            capture_output=True,
            text=True,
            check=True,
        )
        temp = folder / "latest-summary.tmp"
        temp.write_text(result.stdout)
        temp.replace(folder / "latest-summary.txt")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=["v52", "capped", "dose", "pv"])
    study = parser.parse_args().study
    previous = None
    while True:
        newest = max(DATA.glob("curves-????-??-??-????-??-??.parquet"), default=None)
        if newest and newest != previous:
            try:
                refresh(study, newest.name[7:17])
                previous = newest
            except (OSError, subprocess.CalledProcessError) as err:
                print(str(err), getattr(err, "stderr", ""), flush=True)
        time.sleep(8)
