"""Verify the sealed original V5 book and substitute its six evening UTC products."""

import hashlib
import json
from io import BytesIO
from pathlib import Path

from sf_hackathon_client import Order
import numpy as np
import pandas as pd

POLICY = "60mw_evening_original_untrailed_v5"
PRICING_SHA = "bcd02e26040c8bec7d56b96d519a4fd64bb9472dc3a6c7c94789bb5ace26f9de"
FITS = {
    "2025-12-17": "921b7a5a4904bd06bb76fea5a8578d6d4a2310413cb1f7226ff1a9d1f915e41a",
    "2025-12-31": "dcefc2699735c76bf60cdc37cc3f72e1ee4548e37a8cc2e5ddb5fe25b792fd98",
}


def registered_book(status, brief, directory):
    """Return the 60 sealed evening rungs and their provenance for the same open UTC round."""
    r = status["current_round"]
    now, deadline = pd.Timestamp(status["server_time"]), pd.Timestamp(
        r["submission_deadline"]
    )
    day = pd.Timestamp(r["delivery_day"]).date()
    path = Path(directory) / f"{day}.json"
    receipt_bytes = path.read_bytes()
    receipt = json.loads(receipt_bytes)
    gate = pd.Timestamp(brief["simulated_gate_at"])
    if (
        r["state"] != "open"
        or now >= deadline
        or str(status["game"]["id"]) != receipt["game_id"]
    ):
        raise ValueError("V5 forecast does not identify this open game")
    if (
        str(r["id"]) != receipt["round_id"]
        or str(day) != receipt["delivery_day"]
        or gate != pd.Timestamp(receipt["gate"])
        or deadline != pd.Timestamp(receipt["deadline"])
    ):
        raise ValueError("V5 forecast round, day or clock differs")
    saved = pd.Timestamp(receipt["server_after_book"])
    if not saved <= now < deadline or saved >= deadline:
        raise ValueError("V5 forecast was not registered before this open status")
    caps = brief["order_constraints"]
    if (
        receipt["order_constraints"] != caps
        or caps["max_orders_per_side_per_product"] != 10
        or caps["max_buy_mw_per_product"] != 60
        or caps["max_sell_mw_per_product"] != 60
    ):
        raise ValueError("This trial requires the registered 60 MW ten-row limits")
    fit = receipt["model"]
    block = pd.Timestamp(fit["block"], tz="UTC")
    if (
        not block.date() <= day < (block + pd.Timedelta(days=14)).date()
        or fit["block"] not in FITS
        or FITS[fit["block"]] != fit["model_sha256"]
        or receipt["pricing_code_sha256"] != PRICING_SHA
    ):
        raise ValueError("Unpinned V5 model or pricing source")
    if (
        pd.Timestamp(fit["published"]) > saved
        or pd.Timestamp(fit["end_exclusive"]) >= gate
    ):
        raise ValueError("V5 training or publication time exceeds the gate")
    fitted = path.parent.parent / "fits" / fit["block"] / "model.pkl"
    if hashlib.sha256(fitted.read_bytes()).hexdigest() != FITS[fit["block"]]:
        raise ValueError("V5 model artifact digest mismatch")
    path_orders = path.with_name(f"orders-no-trail-{day}.parquet")
    raw = path_orders.read_bytes()
    if hashlib.sha256(raw).hexdigest() != receipt["no_trail_sha256"]:
        raise ValueError("Untrailed V5 order digest mismatch")
    rungs = pd.read_parquet(BytesIO(raw), columns=["buy", "sell", "mw"])
    grid = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True))
    expected = pd.MultiIndex.from_product([grid, range(10)], names=["delivery_utc", "rung"])
    if not grid.equals(pd.date_range(pd.Timestamp(day, tz="UTC"), periods=24, freq="h")) or not rungs.index.equals(expected):
        raise ValueError("Incomplete grid of original V5 rungs")
    if not np.isfinite(rungs.to_numpy()).all() or not rungs[["buy", "sell"]].apply(
        lambda side: side.between(caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"]).all()
    ).all():
        raise ValueError("Invalid V5 limit")
    expected_mw = [9., 8.4, 7.8, 6.9, 6., 5.4, 4.8, 4.2, 3.9, 3.6]
    if not np.array_equal(rungs.mw.to_numpy(), np.tile(expected_mw, len(grid))):
        raise ValueError("Incorrect tapered V5 volumes")
    evening = rungs[rungs.index.get_level_values("delivery_utc").hour >= 18]
    hours = evening.groupby(level="delivery_utc")
    if (hours.buy.max() >= hours.sell.min()).any():
        raise ValueError("Crossing V5 evening market")
    evidence = dict(fit=fit["block"], model_sha256=fit["model_sha256"], pricing_sha256=PRICING_SHA,
                    physical_orders_sha256=receipt["no_trail_sha256"],
                    forecast_receipt_sha256=hashlib.sha256(receipt_bytes).hexdigest(),
                    forecast_server_after_book=receipt["server_after_book"], selected_utc_hours=list(range(18, 24)))
    return evening, evidence


def evening_book(brief, original, evening):
    """Keep the 18 daytime V3 products and insert the six full original evening V5 ladders."""
    if len(original) != 480 or any(order.volume_mw != 6. for order in original):
        raise ValueError("Expected the complete native V3 book")
    counts = {(t, side): 0 for t in brief["products"] for side in ("buy", "sell")}
    for order in original:
        counts[order.delivery_utc, order.side] += 1
    if any(n != 10 for n in counts.values()):
        raise ValueError("Incomplete native V3 product")
    book = [order for order in original if order.delivery_utc.hour < 18]
    for (hour, _), rung in evening.iterrows():
        for side in ("buy", "sell"):
            book.append(Order(hour.to_pydatetime(), side, float(rung[side]), float(rung.mw)))
    return book
