"""Compare 60 and 180 MW quote ladders around the same V3 fair forecast."""

import json
import sqlite3

import numpy as np
import pandas as pd
from replay_v3_allocation import context

NATIVE = np.linspace(0, 1, 10) ** 1.35 * 30.5
THREE = np.array([0.0, 5.0, 15.0])
WEIGHTS = {
    "load": (0.252, 0.244, 0.268, 0.237),
    "wind": (0.665, 0.212, 0.053, 0.070),
    "solar": (0.368, 0.070, 0.374, 0.188),
}


def split_kw(mw, n):
    """Split a per-side cap in MW into n integer-kW orders."""
    quotient, remainder = divmod(round(mw * 1000), n)
    return (quotient + (np.arange(n) < remainder)) / 1000


def live_outlook(ledger):
    """Read gate outlooks from the ledger without reading the current auction's marks."""
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        raw = db.execute(
            "SELECT delivery_utc, outlook_json FROM live_market WHERE voided_by IS NULL"
        ).fetchall()
    return pd.DataFrame(
        [json.loads(row) for _, row in raw], index=pd.to_datetime([stamp for stamp, _ in raw], utc=True)
    )


def gate_utilization(outlook):
    """Return gate residual demand divided by announced thermal MW using auction weights."""

    def weighted(tech):
        values = outlook.reindex(columns=[f"{tech}_forecaster_{i}" for i in range(1, 5)]).to_numpy()
        w = np.asarray(WEIGHTS[tech])
        denominator = np.sum(np.isfinite(values) * w, axis=1)
        return np.divide(
            np.nansum(values * w, axis=1),
            denominator,
            out=np.full(len(values), np.nan),
            where=denominator > 0,
        )

    residual = weighted("load") - weighted("wind") - weighted("solar")
    thermal = outlook.reindex(columns=["thermal_announced_mw"]).to_numpy().ravel()
    return residual / np.clip(thermal, 1.0, None)


def gate_slope(outlook):
    """Return EUR/MWh per MW slope priors from gate residual demand and thermal availability."""
    return utilization_slope(gate_utilization(outlook))


def utilization_slope(util):
    """Return the V4 gate slope prior in EUR/MWh per MW for each forecast utilization."""
    return np.select(
        [util < 0.21, util < 0.36, util < 0.45, util < 0.53, np.isfinite(util)],
        [0.0145, 0.0045, 0.0130, 0.0068, 0.0095],
        default=0.0085,
    )


def marked(bid, ask, vol, c, s, shock):
    """Return fixed-price cash in EUR and filled MWh for a multi-row uncrossed book."""
    buy = (vol * (bid > c[:, None] + shock)).sum(axis=1)
    sell = (vol * (ask < c[:, None] - shock)).sum(axis=1)
    return (buy - sell) * s - (buy + sell) * shock, buy + sell


def plan(frame, cap, outlook, window=28):
    """Build fixed and adaptive phase books from incumbent quotes and earlier released outcomes."""
    b, a, c, s = frame[["v3_buy", "v3_sell", "clearing", "spread"]].to_numpy().T
    n = len(frame)
    lam = gate_slope(outlook.reindex(frame.index))
    clock, signal_rank = context(frame)
    time = frame.index
    days = time.normalize()
    native = split_kw(cap, 10)
    top = round(cap / 3, 3)
    front = np.r_[top, split_kw(cap - top, 9)]
    three = split_kw(cap, 3)
    risk = np.clip(lam / 0.0085, 0.60, 1.45)

    def make(offsets, volumes):
        bid = np.maximum(-500.0, b[:, None] - offsets).round(4)
        ask = np.minimum(1200.0, a[:, None] + offsets).round(4)
        return bid, ask, np.broadcast_to(volumes, bid.shape).copy()

    books = {
        "native": make(NATIVE, native),
        "front": make(NATIVE, front),
        "three": make(THREE, three),
        "slope": make(risk[:, None] * NATIVE, native),
        "one": make(np.array([0.0]), np.array([cap])),
    }
    native_cash = np.stack(
        [marked(*books["native"], c, np.clip(s, -100, 100), shock)[0] for shock in (0, 5)]
    ).mean(axis=0)
    front_cash = np.stack(
        [marked(*books["front"], c, np.clip(s, -100, 100), shock)[0] for shock in (0, 5)]
    ).mean(axis=0)
    delta = (front_cash - native_cash) / cap
    sizes = np.broadcast_to(native, (n, 10)).copy()
    eligible = np.isfinite(delta)
    for day in days.unique():
        gate = day - pd.Timedelta(hours=12)
        avail = (time < gate) & (time >= gate - pd.Timedelta(days=window)) & eligible
        if avail.sum() < 168:
            continue
        idx = np.flatnonzero(days == day)
        v = delta[avail]
        for h, r in set(zip(clock[idx], signal_rank[idx])):
            group = (clock[avail] == h) & (signal_rank[avail] == r)
            b0 = clock[avail] == h
            weights = 0.20 + 0.45 * b0 + group
            expected = np.average(v, weights=weights)
            # Average original and €5 adverse outcomes. Keep native if the last 28
            # days do not support additional weight at the nearest quote by €0.25 per cap MW.
            # Steep physical states require a €0.75 edge for the same shift.
            j = idx[(clock[idx] == h) & (signal_rank[idx] == r)]
            sizes[j[expected > np.where(lam[j] > 0.01, 0.75, 0.25)]] = front
    books["earned"] = make(NATIVE, sizes)
    books["plateau"] = make(np.minimum(1.0, risk)[:, None] * NATIVE, native)
    return books
