"""Get published organizer feeds for local experiments, at most one request per second."""
import argparse
import json
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from sfhackathon import connect
from sfhackathon.fresh_market_data import forecast_revisions

FOLDER = Path(__file__).resolve().parent / "snapshots"


def capture(kind, start=None, end=None):
    """Cache a sanitized brief or published feed rows for UTC dates in [start, end)."""
    FOLDER.mkdir(exist_ok=True)
    with connect(timeout=15, max_retries=0) as client:
        if kind == "brief":
            status = client.get_game_status()
            time.sleep(1)
            brief = client.get_round_brief(status["current_round"]["id"])
            keep = ("delivery_day", "products", "order_constraints", "outlook", "simulated_gate_at", "round_id")
            safe = {key: brief.get(key) for key in keep}
            safe["server_time"] = status["server_time"]
            safe["submission_deadline"] = status["current_round"]["submission_deadline"]
            (FOLDER / f"brief-{safe['delivery_day']}.json").write_text(json.dumps(safe, default=str))
            print(safe["delivery_day"], safe["order_constraints"])
            return
        day = start
        while day < end:
            dest = FOLDER / f"{kind}-{day}.parquet"
            if not dest.exists():
                kw = dict(delivery_from=day, delivery_to=day + timedelta(days=1))
                if kind == "forecasts":
                    response = client.get_forecasts(**kw)
                elif kind == "quotes":
                    response = client.get_commodity_quotes(**kw)
                else:
                    response = client.get_day_ahead_curves(**kw)
                if kind == "curves":
                    products = response.get("products", [])
                    records = []
                    for p in products:
                        records.append(pd.DataFrame({k: p[k] for k in ("price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw")}).assign(delivery_utc=p["delivery_start"]))
                    if not records:
                        raise ValueError(f"No released curves for {day}; keys {list(response)}")
                    frame = pd.concat(records)
                else:
                    frame = pd.DataFrame(response["rows"])
                if not frame.empty:
                    if kind == "forecasts":
                        frame = forecast_revisions(frame).rename_axis("delivery_utc").reset_index()
                    frame.to_parquet(dest, index=False)
                time.sleep(1)
            day += timedelta(days=1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["brief", "forecasts", "quotes", "curves"])
    parser.add_argument("dates", nargs="*", type=date.fromisoformat, metavar="YYYY-MM-DD",
                        help="inclusive start and exclusive end for dated feeds")
    args = parser.parse_args()
    if args.kind == "brief":
        if args.dates:
            parser.error("brief uses the open round and takes no dates")
        capture(args.kind)
    else:
        if len(args.dates) != 2 or args.dates[0] >= args.dates[1]:
            parser.error("provide start and end dates, with the end after the start")
        capture(args.kind, *args.dates)
