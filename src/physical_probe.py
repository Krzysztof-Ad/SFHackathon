"""Verify a gate-sealed original V5 book and mix two prices per side into native V3."""

from collections import defaultdict
from dataclasses import replace
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd

POLICY = "60mw_v5_mixed_two_native"
PRICING_SHA = "bcd02e26040c8bec7d56b96d519a4fd64bb9472dc3a6c7c94789bb5ace26f9de"
FITS = {
    "2026-01-28": "1d60e4360704495f83f39f63e76e99d8cc7ae699758db7d59d15fb630859a21b",
    "2025-12-31": "dcefc2699735c76bf60cdc37cc3f72e1ee4548e37a8cc2e5ddb5fe25b792fd98",
    "2026-01-14": "d7fc88ae3aadb0fcdfeb0b822f7c1fa2ef66823e0ee308f5973570d53b7d150e",
}


def v5_levels(status, brief, directory):
    """Return the signed untrailed V5 levels for the open 60 MW round and the verified source digests."""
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
    prices_path = path.with_name(f"forecast-{day}.parquet")
    raw = prices_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != receipt["forecast_sha256"]:
        raise ValueError("V5 forecast digest mismatch")
    from io import BytesIO

    f = pd.read_parquet(BytesIO(raw), columns=["da", "physical_spread"])
    grid = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True))
    if (
        len(grid) != 24
        or not grid.equals(
            pd.date_range(pd.Timestamp(day, tz="UTC"), periods=24, freq="h")
        )
        or not f.index.equals(grid)
        or not np.isfinite(f.to_numpy()).all()
    ):
        raise ValueError("V5 forecast requires the complete finite hourly grid")
    limits = path.with_name(f"orders-no-trail-{day}.parquet").read_bytes()
    if hashlib.sha256(limits).hexdigest() != receipt["no_trail_sha256"]:
        raise ValueError("V5 untrailed order digest mismatch")
    q = pd.read_parquet(BytesIO(limits), columns=["buy", "sell", "mw"])
    expected = pd.MultiIndex.from_product([grid, range(10)])
    if not q.index.equals(expected) or not np.isfinite(q.to_numpy()).all():
        raise ValueError("Invalid V5 untrailed grid")
    sides = q[["buy", "sell"]].to_numpy()
    if (
        (sides < caps["price_floor_eur_mwh"]).any()
        or (sides > caps["price_cap_eur_mwh"]).any()
        or not np.array_equal(sides, sides.round(4))
    ):
        raise ValueError("V5 limits violate the brief or tick size")
    buy, sell = q.buy.to_numpy().reshape(24, 10), q.sell.to_numpy().reshape(24, 10)
    mw = q.mw.to_numpy().reshape(24, 10)
    if (
        (np.diff(buy, axis=1) > 0).any()
        or (np.diff(sell, axis=1) < 0).any()
        or (buy[:, 0] >= sell[:, 0]).any()
        or (mw <= 0).any()
        or not np.allclose(mw.sum(axis=1), 60, atol=0.00001, rtol=0)
    ):
        raise ValueError("Invalid original V5 rung order or quantities")
    evidence = dict(
        fit=fit["block"],
        model_sha256=fit["model_sha256"],
        pricing_sha256=PRICING_SHA,
        untrailed_orders_sha256=receipt["no_trail_sha256"],
        forecast_sha256=receipt["forecast_sha256"],
        forecast_receipt_sha256=hashlib.sha256(receipt_bytes).hexdigest(),
        forecast_server_after_book=receipt["server_after_book"],
    )
    return q, evidence


def mixed_book(brief, original, levels):
    """Replace ranks 2 and 7 on both sides at their native 6 MW size, restoring the entire hour on a touch or cross."""
    groups = defaultdict(list)
    for index, order in enumerate(original):
        groups[order.delivery_utc, order.side].append(index)
    if len(original) != 480 or len(groups) != 48:
        raise ValueError("Incomplete native V3 book")
    orders = list(original)
    changes = []
    fallback_hours = []
    for t in brief["products"]:
        buys = sorted(groups[t, "buy"], key=lambda i: -original[i].price_eur_mwh)
        sells = sorted(groups[t, "sell"], key=lambda i: original[i].price_eur_mwh)
        if (
            len(buys) != 10
            or len(sells) != 10
            or any(original[i].volume_mw != 6 for i in buys + sells)
        ):
            raise ValueError("Expected ten native 6 MW rungs on both sides")
        if original[buys[0]].price_eur_mwh >= original[sells[0]].price_eur_mwh:
            raise ValueError("Native book already crosses")
        g = levels.loc[t]
        # Both inputs are ordered near-to-far. Rank two is the more competitive of the two replacements.
        if max(original[buys[0]].price_eur_mwh, g.buy.iloc[2]) >= min(
            original[sells[0]].price_eur_mwh, g.sell.iloc[2]
        ):
            fallback_hours.append(t.hour)
            continue
        for side, indices in [("buy", buys), ("sell", sells)]:
            for rank in (2, 7):
                i = indices[rank]
                new = float(g[side].iloc[rank])
                before = original[i]
                if before.price_eur_mwh != new:
                    orders[i] = replace(before, price_eur_mwh=new)
                    changes.append(
                        dict(
                            hour_utc=t.hour,
                            side=side,
                            rank=rank,
                            original_index=i,
                            old_price=before.price_eur_mwh,
                            new_price=new,
                        )
                    )
    return orders, changes, fallback_hours
