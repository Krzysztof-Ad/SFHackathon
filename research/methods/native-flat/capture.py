"""Seal hourly full-V5 or native-V3 choices before each March 23–31 gate."""

import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path
import pandas as pd

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("library", "ledger", "forward", "output"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    sys.path.insert(0, str(a.library))
    from agreement import build

    a.output.mkdir(parents=True, exist_ok=True)
    days = pd.date_range("2026-03-23", "2026-03-31", tz="UTC")
    stop = time.monotonic() + 420
    with sqlite3.connect(a.ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        while time.monotonic() < stop:
            for d in days:
                path = a.output / f"{d.date()}.json"
                src = a.forward / path.name
                if path.exists() or not src.exists():
                    continue
                gate = json.loads(src.read_bytes())
                end = pd.Timestamp(gate["deadline"])
                if pd.Timestamp.now(tz="UTC") >= end:
                    continue
                try:
                    r, n, v, da, nq, vq = build(a, db, d)
                except (KeyError, ValueError, FileNotFoundError):
                    continue
                ts = pd.Timestamp.now(tz="UTC")
                if ts >= end:
                    continue
                keys = (
                    "day",
                    "round",
                    "deadline",
                    "source_utc",
                    "forecast_sha256",
                    "v5_sha256",
                    "native_sha256",
                )
                out = {k: r[k] for k in keys}
                mask = (nq == 0) & (abs(vq) >= 30 - 1e-9)
                out.update(
                    captured=str(ts),
                    native_proxy=nq.tolist(),
                    v5_proxy=vq.tolist(),
                    physical=mask.tolist(),
                )
                with path.open("x") as f:
                    json.dump(out, f)
                print(d.date(), sum(mask), "physical hours", flush=True)
            if (a.output / "2026-03-31.json").exists():
                break
            time.sleep(0.5)
