"""Verify the round's V5 forecast and translate each native V3 ladder by at most five EUR/MWh."""

from collections import defaultdict
from dataclasses import replace
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd

POLICY = "60mw_v5_no_trail_native_cap5"
PRICING_SHA = "bcd02e26040c8bec7d56b96d519a4fd64bb9472dc3a6c7c94789bb5ace26f9de"
FITS = {
    "2025-09-24": "f45dc95ae601dfb1a51fd98ee8063115794111f410bd34161da485e7908b80d2",
    "2025-09-10": "b662b2e9f2e5791de00275b10975aecc6d4446855b3f30db5c517e25957d4b90",
    "2025-07-30": "a56b713e42676c3e5cfd5a47a07f97d70c741ac4add56a4b58b46bc71b5ca3c8",
    "2025-08-13": "8650636fca48fee917c436d168737d8a6cb6320a88a14eb39010b228a2a747ab",
    "2025-08-27": "faf0607e9bf44f50441db0d21a33d54bb6e3fe4afffa224078da862e8093b608",
}


def v5_centers(status, brief, directory):
    """Return the verified untrailed V5 center for all 24 products and the evidence used for this round."""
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
    centers = f.da + (f.physical_spread / 0.45).clip(-35, 35)
    evidence = dict(
        fit=fit["block"],
        model_sha256=fit["model_sha256"],
        pricing_sha256=PRICING_SHA,
        forecast_sha256=receipt["forecast_sha256"],
        forecast_receipt_sha256=hashlib.sha256(receipt_bytes).hexdigest(),
        forecast_server_after_book=receipt["server_after_book"],
    )
    return centers, evidence


def translated_book(brief, original, centers):
    """Shift both native price ladders by one bounded hourly amount and keep ordering, rung sizes and shape intact."""
    groups = defaultdict(list)
    for order in original:
        groups[order.delivery_utc, order.side].append(order)
    if len(original) != 480 or len(groups) != 48:
        raise ValueError("Incomplete native V3 book")
    caps = brief["order_constraints"]
    changes = {}
    for t in brief["products"]:
        b, a = groups[t, "buy"], groups[t, "sell"]
        if len(b) != 10 or len(a) != 10 or any(o.volume_mw != 6 for o in b + a):
            raise ValueError("Expected native 6 MW rungs")
        inside_b = max(o.price_eur_mwh for o in b)
        inside_s = min(o.price_eur_mwh for o in a)
        if abs(inside_s - inside_b - 9) > 0.00011:
            raise ValueError("Cannot recover native center")
        native = (inside_b + inside_s) / 2
        shift = float(np.round(np.clip(centers.loc[t] - native, -5, 5), 4))
        if not np.isfinite(shift):
            raise ValueError("Invalid native price translation")
        if (
            min(o.price_eur_mwh for o in b) + shift < caps["price_floor_eur_mwh"]
            or max(o.price_eur_mwh for o in a) + shift > caps["price_cap_eur_mwh"]
        ):
            raise ValueError("Native translation would violate the product bounds")
        changes[t] = shift
    return [
        replace(
            o,
            price_eur_mwh=float(np.round(o.price_eur_mwh + changes[o.delivery_utc], 4)),
        )
        for o in original
    ]
