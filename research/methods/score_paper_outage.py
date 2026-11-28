"""Score a frozen outage paper book at the organizer's released prices for its round."""

import argparse
from datetime import date, timedelta
import json
import math
from pathlib import Path

import pandas as pd

from sfhackathon import connect


def score_capture(capture, release):
    """Return filled MWh and hypothetical EUR per book and entry shock after complete settlement."""
    delivery = date.fromisoformat(capture["delivery_day"])
    days = release["days"]
    if (str(release["game_id"]) != capture["game_id"] or len(days) != 1
            or str(days[0].get("source_round_id")) != capture["round_id"] or days[0].get("voided_by")):
        raise ValueError("The released day does not identify this valid capture")
    facts = {pd.Timestamp(row["delivery_start"]): row for row in release["market"]}
    hours = pd.date_range(delivery, periods=24, freq="h", tz="UTC")
    if set(facts) != set(hours) or not all(row["realised_available"] for row in facts.values()):
        raise ValueError("Settlement has not released for every captured hour")
    for row in facts.values():
        for key in ("day_ahead_price_eur_mwh", "settlement_price_eur_mwh"):
            if row[key] is None or not math.isfinite(row[key]):
                raise ValueError("The market release contains a missing price")
    books = capture["books"].copy()
    if "v4_outages_only_when_active" not in books:
        # Early captures store identical component books and the frozen per-hour selection signal.
        activated = {pd.Timestamp(h) for h, v in capture["book_predictions"].items() if v["expected_extension_mw"] > 0}
        books["v4_outages_only_when_active"] = [
            order for name in ("v4", "v4_plus_outages") for order in books[name]
            if (pd.Timestamp(order["delivery_utc"]) in activated) == (name == "v4_plus_outages")
        ]
    totals = []
    for name, book in books.items():
        for shift in (0, 5, 15):
            pnl = mwh = 0.0
            for order in book:
                row = facts[pd.Timestamp(order["delivery_utc"])]
                sign = 1 if order["side"] == "buy" else -1
                entry = row["day_ahead_price_eur_mwh"] + sign * shift
                if sign * (order["price_eur_mwh"] - entry) > 0:
                    mwh += order["volume_mw"]
                    pnl += sign * order["volume_mw"] * (row["settlement_price_eur_mwh"] - entry)
            totals.append({"policy": name, "adverse_eur_mwh": shift, "mwh": mwh, "eur": round(pnl, 2)})
    return pd.DataFrame(totals)


def main():
    """Read one captured JSON and score its exact orders against the corresponding released auction."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    capture = json.loads(args.capture.read_text())
    delivery = date.fromisoformat(capture["delivery_day"])
    with connect(timeout=3, max_retries=1) as client:
        release = client.get_round_data(delivery_from=delivery, delivery_to=delivery + timedelta(days=1))
    print(score_capture(capture, release).to_string(index=False))


if __name__ == "__main__":
    main()
