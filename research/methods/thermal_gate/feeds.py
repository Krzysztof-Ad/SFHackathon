"""Cache public released quotes and auction curves in three-day windows for replay."""

import sys, time, datetime as dt
import pandas as pd
from connection import connect
from frozen import DATA as ROOT


def run():
    kind, start, end = sys.argv[1:]
    day = dt.date.fromisoformat(start)
    with connect(timeout=10, max_retries=0) as c:
        while day < dt.date.fromisoformat(end):
            stop = min(
                day + dt.timedelta(days=1 if kind == "curves" else 3),
                dt.date.fromisoformat(end),
            )
            dst = ROOT / f"{kind}-{day}-{stop}.parquet"
            if not dst.exists():
                for attempt in range(3):
                    try:
                        fn = (
                            c.get_day_ahead_curves
                            if kind == "curves"
                            else c.get_commodity_quotes
                        )
                        r = fn(delivery_from=day, delivery_to=stop)
                        if kind == "curves":
                            frames = [
                                pd.DataFrame(
                                    {
                                        k: p[k]
                                        for k in (
                                            "price_eur_mwh",
                                            "cumulative_supply_mw",
                                            "cumulative_demand_mw",
                                        )
                                    }
                                ).assign(delivery_utc=p["delivery_start"])
                                for p in r["products"]
                            ]
                            f = pd.concat(frames)
                        else:
                            f = pd.DataFrame(r["rows"])
                        f.to_parquet(dst, index=False)
                        print(day, len(f), flush=True)
                        break
                    except Exception as ex:
                        print(
                            day,
                            type(ex).__name__,
                            getattr(ex, "status_code", None),
                            flush=True,
                        )
                        time.sleep(3 + 5 * attempt)
                time.sleep(2)
            day = stop


if __name__ == "__main__":
    run()
