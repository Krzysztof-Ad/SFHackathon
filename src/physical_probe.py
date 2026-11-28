"""Convert the frozen predeadline physical paper book into orders for a separate, guarded writer."""

from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd
from sf_hackathon_client import Order


PROBE_MW = 20.0
POLICY = "daytime_midpoint_three_v1"
ARTIFACTS = {
    "model.pkl": "581b7e12730760cb0d5d41410d8ac7ecb5c6f8e02f5e5547428dfc691cee31e0",
    "physical.pkl": "e6d0dbfd89b8279ddfa8b84beba66e6d255a2324183cc90bd40c6d73b4406d1f",
}


def physical_orders(status, brief, directory, mw):
    """Return the matching physical limits at mw per side, rejecting late, incomplete or different-round inputs."""
    r = status["current_round"]
    now = pd.Timestamp(status["server_time"])
    deadline = pd.Timestamp(r["submission_deadline"])
    day = pd.Timestamp(r["delivery_day"]).date()
    receipt_path = Path(directory) / f"forward-{day}.json"
    receipt = json.loads(receipt_path.read_text())
    game_id = str(status["game"]["id"])
    if r["state"] != "open" or now >= deadline:
        raise ValueError("Current auction is closed")
    if receipt.get("game_id") != game_id or str(r["id"]) != receipt["round_id"]:
        raise ValueError("Predeadline receipt belongs to a different game or round")
    if (
        pd.Timestamp(receipt["gate"]) != pd.Timestamp(brief["simulated_gate_at"])
        or pd.Timestamp(receipt["deadline"]) != deadline
    ):
        raise ValueError("Predeadline receipt or brief has different auction times")
    saved = pd.Timestamp(receipt["server_after_book"])
    if saved > now or saved >= deadline:
        raise ValueError(
            "Paper book was not registered before this status and auction deadline"
        )
    if (receipt.get("model_sha256"), receipt.get("phys_sha256")) != (
        ARTIFACTS["model.pkl"],
        ARTIFACTS["physical.pkl"],
    ):
        raise ValueError("Paper book has unexpected model digests")
    caps = brief["order_constraints"]
    if (
        caps["max_orders_per_side_per_product"] != 1
        or min(caps["max_buy_mw_per_product"], caps["max_sell_mw_per_product"]) != 20
        or not (0 < mw <= 20)
        or abs(round(mw * 1000) - mw * 1000) > 1e-8
    ):
        raise ValueError(
            "Physical paper orders require a supported size and the 20 MW single-row phase"
        )
    path = receipt_path.with_suffix(".parquet")
    if hashlib.sha256(path.read_bytes()).hexdigest() != receipt["price_sha256"]:
        raise ValueError("Physical paper book digest mismatch")
    book = pd.read_parquet(path)
    grid = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True))
    if (
        len(grid) != 24
        or not grid.is_unique
        or not book.index.equals(grid)
        or grid[0].date() != day
    ):
        raise ValueError("Paper book products differ from the live brief")
    orders = []
    for product, buy, sell in zip(
        brief["products"], book.phys_buy, book.phys_sell, strict=True
    ):
        if not (
            np.isfinite([buy, sell]).all()
            and caps["price_floor_eur_mwh"] <= buy < sell <= caps["price_cap_eur_mwh"]
        ):
            raise ValueError("Physical paper book contains invalid limits")
        orders.extend(
            [
                Order(product, "buy", float(buy), mw),
                Order(product, "sell", float(sell), mw),
            ]
        )
    return orders


def mixed_probe(brief, original, candidate):
    """Replace three daytime limits per side with V3/physical midpoints at the original 20 MW."""
    from dataclasses import replace

    grid = set(brief["products"])
    physical = {(o.delivery_utc, o.side): o for o in candidate}
    expected = {(product, side) for product in grid for side in ("buy", "sell")}
    if (
        len(grid) != 24
        or len(physical) != 48
        or set(physical) != expected
        or len(original) != 48
        or {(o.delivery_utc, o.side) for o in original} != expected
        or any(o.volume_mw != PROBE_MW for o in (*candidate, *original))
    ):
        raise ValueError(
            "Expected 24 hourly products with one full-size order per side"
        )
    cohort = brief["products"][0].date().toordinal() % 4
    selected = {p for p in grid if 6 <= p.hour <= 17 and p.hour % 4 == cohort}
    if len(selected) != 3:
        raise ValueError(
            "The rotating daytime trial needs exactly three selected products"
        )
    trial = []
    for order in original:
        if order.delivery_utc in selected:
            other = physical[order.delivery_utc, order.side]
            price = float(np.round((order.price_eur_mwh + other.price_eur_mwh) / 2, 4))
            order = replace(order, price_eur_mwh=price)
        trial.append(order)
    return trial, original
