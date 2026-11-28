"""Convert the frozen predeadline physical paper book into orders for a separate, guarded writer."""

from pathlib import Path
from collections import defaultdict
import hashlib
import json
import numpy as np
import pandas as pd
from sfhackathon.strategy import build_ladder_orders


POLICY = "60mw_daylight_midpoint_three"
ARTIFACTS = {
    "model.pkl": "581b7e12730760cb0d5d41410d8ac7ecb5c6f8e02f5e5547428dfc691cee31e0",
    "physical.pkl": "e6d0dbfd89b8279ddfa8b84beba66e6d255a2324183cc90bd40c6d73b4406d1f",
}


def physical_centers(status, brief, directory):
    """Read the frozen hourly physical centers for the matching open 60 MW auction."""
    r = status["current_round"]
    now = pd.Timestamp(status["server_time"])
    deadline = pd.Timestamp(r["submission_deadline"])
    day = pd.Timestamp(r["delivery_day"]).date()
    receipt_path = Path(directory) / f"centers-{day}.json"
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
        receipt.get("kind") != "price_centers"
        or receipt.get("order_constraints") != caps
        or caps["max_orders_per_side_per_product"] != 10
        or caps["max_buy_mw_per_product"] != 60
        or caps["max_sell_mw_per_product"] != 60
    ):
        raise ValueError("Expected the frozen ten-row, 60 MW auction")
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
    centers = book.da + (2 * book.sp2).clip(-35, 35)
    if not np.isfinite(centers).all():
        raise ValueError("Nonfinite physical price center")
    return centers


def mixed_probe(brief, original, physical):
    """Move the native ladder halfway to the physical center on three rotating UTC hours."""
    groups = defaultdict(list)
    for order in original:
        groups[order.delivery_utc, order.side].append(order)
    products = brief["products"]
    cohort = products[0].date().toordinal() % 4
    selected = [p for p in products if 6 <= p.hour <= 17 and p.hour % 4 == cohort]
    if len(selected) != 3 or len(original) != 480:
        raise ValueError("Trial needs a complete 24-hour native book")

    centers = []
    for product in selected:
        bids, asks = groups[product, "buy"], groups[product, "sell"]
        if len(bids) != 10 or len(asks) != 10 or any(o.volume_mw != 6 for o in bids + asks):
            raise ValueError("Trial requires native ten-rung, equal-size ladders")
        best_bid = max(o.price_eur_mwh for o in bids)
        best_ask = min(o.price_eur_mwh for o in asks)
        if abs(best_ask - best_bid - 9) > 0.00011:
            raise ValueError("Cannot recover the native center from the inner limits")
        native = (best_bid + best_ask) / 2
        centers.append((native + physical.loc[product]) / 2)
    replacement = build_ladder_orders({**brief, "products": selected}, np.array(centers))
    if len(replacement) != 60:
        raise ValueError("Midpoint reached an auction boundary")
    return [o for o in original if o.delivery_utc not in selected] + list(replacement)
