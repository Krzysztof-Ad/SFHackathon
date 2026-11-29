"""Cache released live day-ahead curves (one parquet per delivery day) with a paced read-only client.

Usage: python fetch_curves.py OUT_DIR FIRST_DAY LAST_DAY [seconds_between_requests]
Fetches newest days first and skips days already cached. Shares the team's market-data budget with the
live writer, so the default pace is one request every 0.7 s.
"""
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from sfhackathon import connect


def main():
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    first, last = date.fromisoformat(sys.argv[2]), date.fromisoformat(sys.argv[3])
    pace = float(sys.argv[4]) if len(sys.argv) > 4 else 0.7
    with connect(timeout=10.0, max_retries=2) as client:
        d = last
        while d >= first:
            path = out / f"{d.isoformat()}.parquet"
            if not path.exists():
                t0 = time.monotonic()
                try:
                    payload = client.get_day_ahead_curves(delivery_from=d, delivery_to=d + timedelta(days=1))
                    frames = []
                    for product in payload.get("products", []):
                        frames.append(pd.DataFrame({
                            "delivery_utc": product.get("delivery_start") or product.get("delivery_utc"),
                            "price": product["price_eur_mwh"],
                            "supply": product["cumulative_supply_mw"],
                            "demand": product["cumulative_demand_mw"],
                        }))
                    if frames:
                        pd.concat(frames, ignore_index=True).to_parquet(path)
                    else:
                        print("empty", d, list(payload)[:8], flush=True)
                except Exception as error:  # keep going; a later run fills the gap
                    print("fail", d, repr(error)[:200], flush=True)
                time.sleep(max(0.0, pace - (time.monotonic() - t0)))
            d -= timedelta(days=1)
    print("done", len(list(out.glob('*.parquet'))), flush=True)


if __name__ == "__main__":
    main()
