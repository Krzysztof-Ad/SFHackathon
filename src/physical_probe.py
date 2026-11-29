"""Verify the signed V5 source and blend its volume-quantile prices into native V3."""

from collections import defaultdict
from dataclasses import replace
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd

POLICY = "60mw_v5_quantile25"
PRICING_SHA = "bcd02e26040c8bec7d56b96d519a4fd64bb9472dc3a6c7c94789bb5ace26f9de"
FITS = {
    "2026-01-14": "d7fc88ae3aadb0fcdfeb0b822f7c1fa2ef66823e0ee308f5973570d53b7d150e",
    "2025-12-31": "dcefc2699735c76bf60cdc37cc3f72e1ee4548e37a8cc2e5ddb5fe25b792fd98",
    "2025-12-17": "921b7a5a4904bd06bb76fea5a8578d6d4a2310413cb1f7226ff1a9d1f915e41a",
    "2025-12-03": "3b682e6eb08e388121182b02c35926a04d188cbc7e1df92b9c556d1c42019fe8",
    "2025-11-19": "0854ec0009c4d9f9f61be10845a7ab92b72b3edac4055d80e7a881acc9bdd95b",
    "2025-10-08": "83769f5a44953c150e30e74a8640277f640517a0755c1aeb1f90c882f1159d20",
    "2025-10-22": "c192a26a7ccade1c51c0e4ab1bac6045a64d144eb845147a5248bbabfff36ed7",
    "2025-11-05": "08ea4bfb09fc6d9ee4bc80bcd97b16f0a16b584a24e8114fa76519736b1807fd",
    "2025-09-24": "f45dc95ae601dfb1a51fd98ee8063115794111f410bd34161da485e7908b80d2",
    "2025-09-10": "b662b2e9f2e5791de00275b10975aecc6d4446855b3f30db5c517e25957d4b90",
    "2025-07-30": "a56b713e42676c3e5cfd5a47a07f97d70c741ac4add56a4b58b46bc71b5ca3c8",
    "2025-08-13": "8650636fca48fee917c436d168737d8a6cb6320a88a14eb39010b228a2a747ab",
    "2025-08-27": "faf0607e9bf44f50441db0d21a33d54bb6e3fe4afffa224078da862e8093b608",
}


def v5_orders(status, brief, directory):
    """Return the signed original untrailed V5 ladder and proof for the current open 60 MW round."""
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
    prices_path = path.with_name(f"orders-no-trail-{day}.parquet")
    raw = prices_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != receipt["no_trail_sha256"]:
        raise ValueError("Original untrailed V5 book digest mismatch")
    from io import BytesIO

    f = pd.read_parquet(BytesIO(raw), columns=["buy", "sell", "mw"])
    grid = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True))
    index = pd.MultiIndex.from_product([grid, range(10)], names=["delivery_utc", "rung"])
    if (
        len(grid) != 24
        or not grid.equals(
            pd.date_range(pd.Timestamp(day, tz="UTC"), periods=24, freq="h")
        )
        or not f.index.equals(index)
        or not np.isfinite(f.to_numpy()).all()
    ):
        raise ValueError("V5 source requires all ten finite rungs for every delivery hour")
    evidence = dict(
        fit=fit["block"],
        model_sha256=fit["model_sha256"],
        pricing_sha256=PRICING_SHA,
        no_trail_sha256=receipt["no_trail_sha256"],
        forecast_receipt_sha256=hashlib.sha256(receipt_bytes).hexdigest(),
        forecast_server_after_book=receipt["server_after_book"],
    )
    return f, evidence


def quantile_book(brief, original, source):
    """Keep native 6 MW rungs and blend limits at the tapered source's 3,9,…57 MW points."""
    groups = defaultdict(list)
    for index, order in enumerate(original):
        groups[order.delivery_utc, order.side].append(index)
    if len(original) != 480 or len(groups) != 48:
        raise ValueError("Incomplete native V3 book")
    caps = brief["order_constraints"]
    floor, ceiling = caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"]
    orders = list(original)
    changes = []
    for product in brief["products"]:
        grid = source.loc[product]
        volume = grid.mw.to_numpy()
        pure_buy, pure_sell = grid.buy.to_numpy(), grid.sell.to_numpy()
        if (
            (volume <= 0).any() or not np.isclose(volume.sum(), 60, rtol=0, atol=.001)
            or (np.diff(pure_buy) > 0).any() or (np.diff(pure_sell) < 0).any()
            or pure_buy.max() >= pure_sell.min()
        ):
            raise ValueError("Invalid original V5 volume ladder")
        ranks = np.searchsorted(volume.cumsum(), np.arange(3, 60, 6), side="left")
        prices = {}
        for side, pure in (("buy", pure_buy), ("sell", pure_sell)):
            idx = sorted(groups[product, side], key=lambda i: original[i].price_eur_mwh,
                         reverse=side == "buy")
            if len(idx) != 10 or any(original[i].volume_mw != 6 for i in idx):
                raise ValueError("Expected ten native 6 MW rungs per side")
            old = np.array([original[i].price_eur_mwh for i in idx])
            blended = np.round(.75 * old + .25 * pure[ranks], 4)
            prices[side] = blended
            for i, before, after in zip(idx,old,blended,strict=True):
                if before != after:
                    orders[i] = replace(original[i], price_eur_mwh=float(after))
                    changes.append({"hour_utc": product.hour, "index": i, "old": float(before),
                                    "new": float(after)})
        if (
            prices["buy"].max() >= prices["sell"].min()
            or any((v < floor).any() or (v > ceiling).any() for v in prices.values())
        ):
            raise ValueError("Rounded blend would self-cross or exceed the active price bounds")
    return orders, changes
