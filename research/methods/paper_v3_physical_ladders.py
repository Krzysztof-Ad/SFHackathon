"""Freeze four wider-phase paper books after the SDK confirms an open auction."""

import argparse
import hashlib
import json
import sqlite3
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from replay_v3_allocation import LEDGER
from replay_v3_physical_ladders import cross_books, physical_center, verified_capture
from sf_hackathon_client import APIError
from sfhackathon import connect
from v3_allocation_ladders import split_kw, utilization_slope


def accepted_native(ledger, round_id, products, caps):
    """Read the current accepted native ladder and recover each hourly V3 center."""
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        accepted = db.execute(
            "SELECT payload FROM rounds WHERE round_id=? AND state='accepted'", (round_id,)
        ).fetchone()
    if accepted is None:
        return None
    book = pd.DataFrame(json.loads(accepted[0])["orders"])
    book["delivery_utc"] = pd.to_datetime(book.delivery_utc, utc=True)
    rows = caps["max_orders_per_side_per_product"]
    cap = caps["max_buy_mw_per_product"]
    sizes = split_kw(cap, rows)
    if len(book) != len(products) * rows * 2 or not book.delivery_utc.isin(products).all():
        raise ValueError("Accepted book does not have all native ladder products and rows")
    prices = []
    for side in ("buy", "sell"):
        grouped = book[book.side == side].groupby("delivery_utc", sort=True)
        if len(grouped) != len(products) or not grouped.size().eq(rows).all():
            raise ValueError("Accepted book has a missing or repeated hourly side")
        groups = [group.sort_values("price_eur_mwh", ascending=side == "sell") for _, group in grouped]
        actual_sizes = np.array([group.volume_mw.to_numpy() for group in groups])
        if not np.allclose(actual_sizes, sizes, rtol=0, atol=1e-9):
            raise ValueError("Accepted book volumes differ from native V3 sizes")
        prices.append(np.array([group.price_eur_mwh.to_numpy() for group in groups]))
    bids, asks = prices
    center = (bids[:, 0] + asks[:, 0]) / 2
    volumes = np.broadcast_to(sizes, bids.shape)
    native = np.stack((bids, asks, volumes))
    expected = cross_books(
        center,
        center,
        np.full(len(center), 0.0085),
        cap,
        rows,
        caps["price_floor_eur_mwh"],
        caps["price_cap_eur_mwh"],
    )["V3_native"]
    if not np.allclose(expected, native, atol=0.000101, rtol=0):
        raise ValueError("Accepted book prices differ from native V3 spacing")
    return center, native


def capture(client, ledger, centers, output):
    """Store paper-only cross prices after verifying cap, product grid and server deadline."""
    paths = sorted(centers.glob("centers-*.json"))
    if not paths:
        return
    path = paths[-1]
    receipt = json.loads(path.read_text())
    destination = output / f"ladders-{receipt['delivery_day']}.json"
    if destination.exists() or pd.Timestamp(receipt["deadline"]) <= pd.Timestamp.now(tz="UTC"):
        return
    saved, receipt = verified_capture(path.with_suffix(".parquet"))
    if saved is None or receipt.get("kind") != "price_centers":
        return
    caps = receipt["order_constraints"]
    cap = caps["max_buy_mw_per_product"]
    rows = caps["max_orders_per_side_per_product"]
    if cap not in (60, 180) or caps["max_sell_mw_per_product"] != cap or rows != 10:
        return
    incumbent = accepted_native(ledger, receipt["round_id"], saved.index, caps)
    if incumbent is None:
        return
    center, native = incumbent
    physical = physical_center(saved)
    lam = utilization_slope(saved.util.to_numpy())
    floor, ceiling = caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"]
    books = cross_books(center, physical, lam, cap, rows, floor, ceiling)
    books["V3_native"] = native
    if any(not np.isfinite(book).all() or not (book[0] < book[1]).all() for book in books.values()):
        raise ValueError("Candidate books contain invalid or crossed price levels")
    status = client.get_game_status()
    round_info = status["current_round"]
    checked = pd.Timestamp(status["server_time"])
    deadline = pd.Timestamp(round_info["submission_deadline"])
    limits = round_info["order_limits"]
    if (
        str(status["game"]["id"]) != receipt["game_id"]
        or str(round_info["id"]) != receipt["round_id"]
        or round_info["state"] != "open"
        or deadline != pd.Timestamp(receipt["deadline"])
        or not (
            pd.Timestamp(receipt["server_after_book"]) <= checked < deadline - pd.Timedelta(seconds=2)
        )
        or any(limits.get(key) != value for key, value in caps.items() if key in limits)
    ):
        return
    content = json.dumps(
        {
            "round_id": receipt["round_id"],
            "game_id": receipt["game_id"],
            "gate": receipt["gate"],
            "capture_time": datetime.now(UTC).isoformat(),
            "server_verified_at": str(checked),
            "logged_deadline": str(deadline),
            "order_constraints": caps,
            "physical_price_sha256": receipt["price_sha256"],
            "physical_model_sha256": receipt["phys_sha256"],
            "delivery": [product.isoformat() for product in saved.index],
            "books": {str(cap): {name: book.tolist() for name, book in books.items()}},
        },
        sort_keys=True,
    )
    with destination.open("x") as file:
        file.write(content)
    print(destination, hashlib.sha256(content.encode()).hexdigest(), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=LEDGER)
    parser.add_argument("--centers", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=900)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    stop = time.monotonic() + args.seconds
    print(f"Watching {args.centers} for wider-phase receipts", flush=True)
    with connect(timeout=3, max_retries=0) as client:
        while time.monotonic() < stop:
            try:
                capture(client, args.ledger, args.centers, args.output)
            except (APIError, OSError, ValueError) as error:
                print(f"No paper capture on this poll ({error})", flush=True)
            time.sleep(2)


if __name__ == "__main__":
    main()
