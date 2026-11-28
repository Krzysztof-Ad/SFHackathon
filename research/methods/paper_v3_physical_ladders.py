"""Build and freeze wider-phase paper books after the SDK confirms an open auction."""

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
from replay_v3_directional_size import confirmed_direction, size_books
from replay_v3_physical_ladders import (
    around_center,
    cross_books,
    daylight_books,
    physical_center,
    verified_capture,
)
from sf_hackathon_client import APIError, Order
from sfhackathon import connect
from v3_allocation_ladders import split_kw, utilization_slope


def native_ladder(orders, products, caps):
    """Validate the full native ladder and recover each V3 center in UTC product order."""
    book = pd.DataFrame(orders)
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


def accepted_native(ledger, round_id):
    """Return exact original order dictionaries and accepted-book evidence from SQLite."""
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        accepted = db.execute(
            "SELECT payload, evidence FROM rounds WHERE round_id=? AND state='accepted'", (round_id,)
        ).fetchone()
    if accepted is None or not accepted[1]:
        return None
    original = json.loads(accepted[0])["orders"]
    evidence = json.loads(accepted[1]) or {}
    evidence["book_sha256"] = hashlib.sha256(accepted[0].encode()).hexdigest()
    return original, evidence


def native_reference(ledger, original, acceptance, products, caps, deadline):
    """Recover the native book or its pinned, pre-submit trial shadow from the local ledger folder."""
    try:
        center, native = native_ladder(original, products, caps)
    except ValueError as invalid:
        for path in (ledger.parent / "trials").glob(f"*/{acceptance['round_id']}.json"):
            raw = path.read_bytes()
            shadow = json.loads(raw)
            if (
                shadow.get("round_id") != acceptance["round_id"]
                or shadow.get("incumbent_release") != "f0b3bba366e74a8fed5c0f0d91f2ba6b3863e7ff"
                or not shadow.get("used")
                or pd.Timestamp(shadow["captured"]) >= min(pd.Timestamp(acceptance["accepted_at"]), deadline)
            ):
                continue
            original = shadow["full_v3"]
            center, native = native_ladder(original, products, caps)
            acceptance["trial_shadow_sha256"] = hashlib.sha256(raw).hexdigest()
            acceptance["trial_shadow_captured"] = shadow["captured"]
            return original, center, native
        raise invalid
    return original, center, native


def phase_cap(caps):
    """Return the supported symmetric 60 or 180 MW cap for ten-rung products."""
    cap = caps["max_buy_mw_per_product"]
    if (
        cap not in (60, 180)
        or caps["max_sell_mw_per_product"] != cap
        or caps["max_orders_per_side_per_product"] != 10
    ):
        raise ValueError("Wider-phase paper requires ten rows and symmetric 60 or 180 MW caps")
    return cap


def capture_is_open(status, receipt, caps):
    """Check the receipt against the same still-open round and two seconds of server time."""
    current = status.get("current_round")
    if not current or current["state"] != "open":
        return False
    actual = current["order_limits"]
    now = pd.Timestamp(status["server_time"])
    deadline = pd.Timestamp(current["submission_deadline"])
    return (
        str(status["game"]["id"]) == receipt["game_id"]
        and str(current["id"]) == receipt["round_id"]
        and deadline == pd.Timestamp(receipt["deadline"])
        and pd.Timestamp(receipt["server_after_book"]) <= now < deadline - pd.Timedelta(seconds=2)
        and all(caps[key] == value for key, value in actual.items() if key in caps)
    )


def daylight_ladders(saved, caps, center, native):
    """Return four daylight books whose night prices exactly match the supplied native book."""
    products = saved.index
    cap = phase_cap(caps)
    physical = physical_center(saved)
    lam = utilization_slope(saved.util.to_numpy())
    floor, ceiling = caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"]
    books = daylight_books(center, physical, lam, products, cap, floor=floor, ceiling=ceiling)
    night = (products.hour < 6) | (products.hour > 17)
    for book in books.values():
        book[:, night] = native[:, night]
    books["V3_native"] = native
    return books


def plan_daylight_orders(status, brief, original, center_path, *, slope_span=False):
    """Return SDK candidate orders and an exact full V3 shadow, with no API writes.

    Supply the pinned V3 plan built for this active brief before any changes,
    a status read newer than the center receipt, and the checksummed center Parquet.
    """
    saved, receipt = verified_capture(Path(center_path))
    caps = brief["order_constraints"]
    products = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True))
    if (
        saved is None
        or receipt.get("kind") != "price_centers"
        or not capture_is_open(status, receipt, caps)
        or str(brief.get("round_id", receipt["round_id"])) != receipt["round_id"]
        or pd.Timestamp(brief["simulated_gate_at"]) != pd.Timestamp(receipt["gate"])
        or receipt["order_constraints"] != caps
        or not products.equals(saved.index)
    ):
        raise ValueError("Thermal center receipt does not match the active brief and time")
    shadow = tuple(original)
    center, native = native_ladder([order.to_json() for order in shadow], products, caps)
    books = daylight_ladders(saved, caps, center, native)
    bid, ask, volume = books["midpoint_day_slope" if slope_span else "midpoint_native"]
    if not np.isfinite([bid, ask, volume]).all() or not (bid < ask).all():
        raise ValueError("Candidate ladder contains invalid or crossed prices")
    daylight = (products.hour >= 6) & (products.hour <= 17)
    candidate = [
        order for order in shadow if order.delivery_utc.hour < 6 or order.delivery_utc.hour > 17
    ]
    for i in np.flatnonzero(daylight):
        for side, prices in (("buy", bid), ("sell", ask)):
            candidate.extend(
                Order(brief["products"][i], side, price, size)
                for price, size in zip(prices[i], volume[i], strict=True)
            )
    return tuple(candidate), shadow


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
    cap = phase_cap(caps)
    incumbent = accepted_native(ledger, receipt["round_id"])
    if incumbent is None:
        return
    original, acceptance = incumbent
    original, center, native = native_reference(
        ledger, original, acceptance, saved.index, caps, pd.Timestamp(receipt["deadline"])
    )
    daylight = daylight_ladders(saved, caps, center, native)
    physical = physical_center(saved)
    lam = utilization_slope(saved.util.to_numpy())
    floor, ceiling = caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"]
    books = cross_books(center, physical, lam, cap, floor=floor, ceiling=ceiling)
    books.update(daylight)
    direction = confirmed_direction(saved)
    books.update(size_books(native, direction))
    span14 = 4.5 + 14 * np.linspace(0.0, 1.0, 10) ** 1.35
    books["tight14"] = around_center(center, span14, split_kw(cap, 10), floor, ceiling)
    books["V3_native"] = native
    if any(not np.isfinite(book).all() or not (book[0] < book[1]).all() for book in books.values()):
        raise ValueError("Candidate books contain invalid or crossed price levels")
    status = client.get_game_status()
    if (
        not capture_is_open(status, receipt, caps)
        or str(acceptance.get("game_id")) != receipt["game_id"]
        or str(acceptance.get("round_id")) != receipt["round_id"]
    ):
        return
    checked = pd.Timestamp(status["server_time"])
    deadline = pd.Timestamp(status["current_round"]["submission_deadline"])
    write_capture(
        destination,
        receipt,
        caps,
        original,
        acceptance,
        checked,
        deadline,
        saved.index,
        books,
        direction,
    )


def write_capture(
    destination, receipt, caps, original, acceptance, checked, deadline, products, books, direction
):
    """Freeze one predeadline output, retaining exact V3 orders and source provenance."""
    cap = phase_cap(caps)
    content = json.dumps(
        {
            "round_id": receipt["round_id"],
            "game_id": receipt["game_id"],
            "gate": receipt["gate"],
            "capture_time": datetime.now(UTC).isoformat(),
            "server_verified_at": str(checked),
            "logged_deadline": str(deadline),
            "order_constraints": caps,
            "incumbent_acceptance": acceptance,
            "full_v3": original,
            "size_rule_direction": direction.tolist(),
            "physical_price_sha256": receipt.get("price_sha256"),
            "physical_model_sha256": receipt.get("phys_sha256"),
            "delivery": [product.isoformat() for product in products],
            "books": {str(cap): {name: book.tolist() for name, book in books.items()}},
        },
        sort_keys=True,
    )
    scratch = destination.with_suffix(".tmp")
    scratch.write_text(content)
    scratch.rename(destination)
    print(destination, hashlib.sha256(content.encode()).hexdigest(), flush=True)


def track_first_phase(client, output, scheduled):
    """Register exactly 12 expected delivery dates from the first verified open 60 MW status."""
    path = output / "first-60-schedule.json"
    if path.exists() or pd.Timestamp.now(tz="UTC") < scheduled:
        return
    status = client.get_game_status()
    r = status.get("current_round")
    if not r or r["state"] != "open" or pd.Timestamp(status["server_time"]) < scheduled:
        return
    caps = r.get("order_limits") or {}
    if (
        caps.get("max_buy_mw_per_product") != 60
        or caps.get("max_sell_mw_per_product") != 60
        or caps.get("max_orders_per_side_per_product") != 10
    ):
        return
    first = pd.Timestamp(r["delivery_day"], tz="UTC")
    payload = {
        "game_id": str(status["game"]["id"]),
        "scheduled_utc": str(scheduled),
        "first_seen_at": str(status["server_time"]),
        "first_round_id": str(r["id"]),
        "first_deadline": str(r["submission_deadline"]),
        "delivery_days": [str(day.date()) for day in pd.date_range(first, periods=12, freq="D")],
    }
    content = json.dumps(payload, sort_keys=True)
    scratch = path.with_suffix(".tmp")
    scratch.write_text(content)
    scratch.rename(path)
    print("First verified 60 MW round", content, flush=True)


def fallback_scheduled_phase(client, ledger, output):
    """Freeze native-only controls late in the round for dates in a registered 60 MW cohort."""
    schedules = [json.loads(path.read_text()) for path in output.glob("*-60-schedule.json")]
    if not schedules:
        return
    game_id = schedules[0]["game_id"]
    days = {
        day for schedule in schedules if schedule["game_id"] == game_id for day in schedule["delivery_days"]
    }
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        row = db.execute(
            """SELECT rounds.round_id, payload, evidence FROM rounds
            WHERE state='accepted' AND json_extract(evidence,'$.game_id')=?
            ORDER BY json_extract(evidence,'$.accepted_at') DESC LIMIT 1""",
            (game_id,),
        ).fetchone()
    if row is None:
        return
    rid, raw, evidence = row
    acceptance = json.loads(evidence)
    age = (pd.Timestamp.now(tz="UTC") - pd.Timestamp(acceptance["accepted_at"])).total_seconds()
    if not 16 <= age <= 27:
        return
    original = json.loads(raw)["orders"]
    products = pd.DatetimeIndex(sorted({pd.Timestamp(order["delivery_utc"]) for order in original}))
    if len(products) != 24:
        return
    day = str(products[0].date())
    destination = output / f"ladders-{day}.json"
    if day not in days or destination.exists():
        return
    status = client.get_game_status()
    r = status.get("current_round")
    if (
        not r
        or str(r["id"]) != rid
        or r["state"] != "open"
        or str(status["game"]["id"]) != game_id
    ):
        return
    checked = pd.Timestamp(status["server_time"])
    deadline = pd.Timestamp(r["submission_deadline"])
    if not 2.5 < (deadline - checked).total_seconds() <= 8.0:
        return
    brief = client.get_round_brief(rid)
    caps = brief["order_constraints"]
    cap = phase_cap(caps)
    if (
        cap != 60
        or not pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True)).equals(products)
        or pd.Timestamp.now(tz="UTC") >= deadline - pd.Timedelta(seconds=1)
    ):
        return
    original, center, native = native_reference(ledger, original, acceptance, products, caps, deadline)
    direction = np.zeros(len(products))
    books = size_books(native, direction)
    span14 = 4.5 + 14 * np.linspace(0.0, 1.0, 10) ** 1.35
    books["tight14"] = around_center(
        center, span14, split_kw(cap, 10), caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"]
    )
    acceptance["book_sha256"] = hashlib.sha256(raw.encode()).hexdigest()
    receipt = {
        "round_id": rid,
        "game_id": game_id,
        "gate": str(brief["simulated_gate_at"]),
    }
    write_capture(
        destination, receipt, caps, original, acceptance, checked, deadline, products, books, direction
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=LEDGER)
    parser.add_argument("--centers", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=900)
    parser.add_argument(
        "--track-first-60", type=pd.Timestamp, help="Scheduled real UTC start for the first 60 MW cohort"
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    stop = time.monotonic() + args.seconds
    print(f"Watching {args.centers} for wider-phase receipts", flush=True)
    with connect(timeout=3, max_retries=0) as client:
        while time.monotonic() < stop:
            try:
                if args.track_first_60 is not None:
                    track_first_phase(client, args.output, args.track_first_60)
                capture(client, args.ledger, args.centers, args.output)
                if args.track_first_60 is not None:
                    fallback_scheduled_phase(client, args.ledger, args.output)
            except (APIError, OSError, ValueError) as error:
                print(f"No paper capture on this poll ({error})", flush=True)
            time.sleep(2)


if __name__ == "__main__":
    main()
