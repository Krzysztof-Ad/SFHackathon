"""Verify the round's V5 forecast and reprice one eligible morning V3 bid without crossing its native hedge."""

from collections import defaultdict
from dataclasses import replace
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd

POLICY = "60mw_v5_morning_limited_outer_buy"
PRICING_SHA = "bcd02e26040c8bec7d56b96d519a4fd64bb9472dc3a6c7c94789bb5ace26f9de"
FITS = {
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


def v5_forecast(status, brief, directory):
    """Return the signed original DA and pure physical spread for the current open 60 MW round, with audit evidence."""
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
    evidence = dict(
        fit=fit["block"],
        model_sha256=fit["model_sha256"],
        pricing_sha256=PRICING_SHA,
        forecast_sha256=receipt["forecast_sha256"],
        forecast_receipt_sha256=hashlib.sha256(receipt_bytes).hexdigest(),
        forecast_server_after_book=receipt["server_after_book"],
    )
    return f, evidence


def morning_book(brief, original, forecast):
    """Price only the least competitive 6 MW buy at 06–11 UTC if the pure V5 spread exceeds €5/MWh."""
    groups = defaultdict(list)
    for index, order in enumerate(original):
        groups[order.delivery_utc, order.side].append(index)
    if len(original) != 480 or len(groups) != 48:
        raise ValueError("Incomplete native V3 book")
    orders = list(original)
    changes = []
    ceiling = int(round(brief["order_constraints"]["price_cap_eur_mwh"] * 10000))
    for t in brief["products"]:
        buys, sells = groups[t, "buy"], groups[t, "sell"]
        if (
            len(buys) != 10
            or len(sells) != 10
            or any(original[i].volume_mw != 6 for i in buys + sells)
        ):
            raise ValueError("Expected ten native 6 MW rungs on both sides")
        row = forecast.loc[t]
        if not 6 <= t.hour <= 11 or row.physical_spread <= 5:
            continue
        # Use the last original row if bound-clipped native prices tie on the outer rung.
        i = min(buys, key=lambda j: (original[j].price_eur_mwh, -j))
        old = int(np.rint(original[i].price_eur_mwh * 10000))
        ask = int(np.rint(min(original[j].price_eur_mwh for j in sells) * 10000))
        best_bid = int(np.rint(max(original[j].price_eur_mwh for j in buys) * 10000))
        if best_bid >= ask:
            raise ValueError("Native V3 sides already cross")
        target = int(np.rint((row.da + row.physical_spread - 5) * 10000))
        new = max(old, min(target, ask - 1, ceiling))
        if new > old:
            orders[i] = replace(original[i], price_eur_mwh=new / 10000)
            changes.append(
                dict(
                    hour_utc=t.hour,
                    original_index=i,
                    da=float(row.da),
                    physical_spread=float(row.physical_spread),
                    old_bid=old / 10000,
                    new_bid=new / 10000,
                    native_best_ask=ask / 10000,
                )
            )
    return orders, changes
