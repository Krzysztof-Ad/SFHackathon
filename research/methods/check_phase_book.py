"""Read the current auction and verify its accepted V3 book against the team's local receipt."""

import argparse
import json
import math
import sqlite3
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from sfhackathon import connect


def order_key(order):
    """Normalize timestamps and numbers so official and local order rows compare exactly."""
    timestamp = order["delivery_utc"]
    if isinstance(timestamp, str):
        timestamp = datetime.fromisoformat(timestamp)
    return (
        timestamp.astimezone(UTC),
        order["side"],
        float(order["price_eur_mwh"]),
        float(order["volume_mw"]),
    )


def inspect(client, ledger):
    """Read a single round by ID and check all rows, its accepted time, and durable submission identity."""
    status = client.get_game_status()
    current = status["current_round"]
    rid = str(current["id"])
    brief = client.get_round_brief(rid)
    book = client.get_orders(rid)
    caps = brief["order_constraints"]
    if (
        str(book["round_id"]) != rid
        or str(brief["delivery_day"]) != str(current["delivery_day"])
        or brief.get("voided_by")
        or book.get("voided_by")
        or current.get("voided_by")
    ):
        raise ValueError("Round mismatch or void")
    receipt = book.get("submission")
    if not receipt:
        raise ValueError(f"Round {current['number']} has no accepted book yet")
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        row = db.execute(
            "SELECT payload, evidence FROM rounds WHERE round_id=? AND state='accepted'",
            (rid,),
        ).fetchone()
    if row is None:
        raise ValueError(f"Round {current['number']} has no local acceptance yet")
    request, local = map(json.loads, row)
    if (
        str(receipt["submission_id"]) != request["submission_id"]
        or str(receipt["submission_id"]) != local["submission_id"]
        or book["revision"] != local["revision"]
        or receipt["order_count"] != len(book["orders"])
        or sorted(map(order_key, book["orders"]))
        != sorted(map(order_key, request["orders"]))
    ):
        raise ValueError("Official receipt or orders differ from the local writer")
    deadline_margin = (
        current["submission_deadline"] - receipt["accepted_at"]
    ).total_seconds()
    if deadline_margin <= 0:
        raise ValueError("Late acceptance")
    rows = defaultdict(list)
    products = set(brief["products"])
    sides = ("buy", "sell")
    for hour, side, price, volume in map(order_key, book["orders"]):
        if (
            hour not in products
            or side not in sides
            or not math.isfinite(volume)
            or volume <= 0
            or not caps["price_floor_eur_mwh"] <= price <= caps["price_cap_eur_mwh"]
        ):
            raise ValueError("Invalid product, side, price or MW")
        rows[hour, side].append(volume)
    totals, counts = [], []
    for hour in products:
        for side in sides:
            amounts = rows[hour, side]
            total = round(sum(amounts), 3)
            if (
                len(amounts) > caps["max_orders_per_side_per_product"]
                or total > caps[f"max_{side}_mw_per_product"]
            ):
                raise ValueError("Hourly side exceeds the brief")
            counts.append(len(amounts))
            totals.append(total)
    return {
        "round": current["number"],
        "round_id": rid,
        "delivery": str(current["delivery_day"]),
        "interval_s": current["round_interval_seconds"],
        "cap_mw": caps["max_buy_mw_per_product"],
        "row_limit": caps["max_orders_per_side_per_product"],
        "products": len(products),
        "revision": book["revision"],
        "order_rows": len(book["orders"]),
        "rows_per_hour_side": sorted(set(counts)),
        "mw_per_hour_side": sorted(set(totals)),
        "mw_per_row": sorted({mw for group in rows.values() for mw in group}),
        "accepted_utc": receipt["accepted_at"].isoformat(),
        "seconds_before_deadline": round(deadline_margin, 3),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--ledger",
        type=Path,
        default=Path.home() / ".local/state/sfhackathon/live/ledger.sqlite3",
    )
    args = p.parse_args()
    with connect(timeout=3, max_retries=0) as client:
        print(json.dumps(inspect(client, args.ledger), indent=2))
