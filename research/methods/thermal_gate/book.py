"""Convert the frozen predeadline physical paper book into orders for a separate, guarded writer."""

from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd
from sf_hackathon_client import Order
from frozen import ARTIFACTS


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
