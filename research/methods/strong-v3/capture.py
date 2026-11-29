"""Capture native spread components before gate close using the premium25 recovery study."""

import argparse
import hashlib
import json
import sqlite3
import sys
import time
from pathlib import Path

import pandas as pd


def capture(args, db, components, day):
    """Record a daily reconstruction only while the official gate is open."""
    dest = args.output / f"{day}.json"
    if dest.exists():
        return True
    gate = args.gates / dest.name
    if not gate.exists():
        return False
    g = json.loads(gate.read_bytes())
    deadline = pd.Timestamp(g["deadline"])
    if pd.Timestamp.now("UTC") >= deadline:
        return True
    row = db.execute(
        "select payload from rounds where round_id=? and state='accepted'",
        (g["round_id"],),
    ).fetchone()
    if row is None:
        return False
    try:
        f = components.recover(day, components.dataset())
    except FileNotFoundError:
        return False
    err = float(components.checked(f, json.loads(row[0])["orders"]))
    now = pd.Timestamp.now("UTC")
    if now >= deadline:
        return True
    record = dict(
        day=day,
        round_id=g["round_id"],
        deadline=str(deadline),
        captured=str(now),
        max_fair_error=err,
        matched=err <= 0.000051,
        source_sha256=hashlib.sha256(row[0].encode()).hexdigest(),
        da=f.native_da.tolist(),
        spread=f.native_spread.tolist(),
        fair=f.center.tolist(),
    )
    with dest.open("x") as out:
        json.dump(record, out, allow_nan=False)
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("components", "ledger", "gates", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("days", nargs="+")
    parser.add_argument("--wait-seconds", type=int, default=240)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    sys.path.insert(0, str(args.components))
    import components

    stop = time.monotonic() + args.wait_seconds
    with (
        components.threadpool_limits(limits=1),
        sqlite3.connect(args.ledger.resolve().as_uri() + "?mode=ro", uri=True) as db,
    ):
        days = args.days
        while days and time.monotonic() < stop:
            days = [d for d in days if not capture(args, db, components, d)]
            if days:
                time.sleep(0.7)
