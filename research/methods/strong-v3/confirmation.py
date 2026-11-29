"""Replay the teammate's same-sign trend rule on independently verified 60 MW native books."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def book(native, center, sign, floor, ceiling):
    """Tighten the preferred side and move opposing quotes eight EUR/MWh away from the market."""
    bids, asks, buy, sell = native
    distance = 1.5 + 14 * np.linspace(0, 1, 10) ** 1.35
    weights = np.linspace(1.8, 0.4, 10)
    units = np.floor(60000 * weights / weights.sum()).astype(int)
    remainder = 60000 * weights / weights.sum() - units
    units[np.argsort(-remainder)[: 60000 - units.sum()]] += 1
    if sign > 0:
        bids, asks, buy = center - distance, asks + 8, units / 1000
    else:
        bids, asks, sell = bids - 8, center + distance, units / 1000
    bids, asks = np.round(bids, 4), np.round(asks, 4)
    return (
        np.minimum(bids[bids >= floor], ceiling),
        np.maximum(asks[asks <= ceiling], floor),
        buy[bids >= floor],
        sell[asks <= ceiling],
    )


def replay(args, engine, db):
    """Compare native and candidate after verifying the original clearing price and side fills."""
    data = pd.read_parquet(args.verified)
    rows = []
    for day, cohort in data.groupby(data.hour.dt.normalize()):
        name = str(day.date())
        gate = day - pd.Timedelta(hours=12)
        receipt = json.loads((args.gates / f"{name}.json").read_bytes())
        observations = pd.read_parquet(args.inputs / f"hourly-{name}.parquet")
        window = observations.loc[
            (observations.index >= gate - pd.Timedelta(days=1))
            & (observations.index < gate)
        ]
        previous = (
            window.realised_price_eur_mwh - window.day_ahead_price_eur_mwh
        ).dropna()
        trend = previous.clip(-140, 140).mean() if len(previous) >= 18 else np.nan
        market = pd.read_parquet(
            args.curves / f"curves-{name}-{(day + pd.Timedelta(days=1)).date()}.parquet"
        ).groupby("delivery_utc")
        outcome = db.execute(
            "select data from results where complete=1 and round_id=?",
            (receipt["round_id"],),
        ).fetchone()
        own = engine.order_frame(json.loads(outcome[0])["orders"]).groupby(
            "delivery_utc"
        )
        caps = receipt["order_constraints"]
        for h in cohort.itertuples():
            activate = abs(trend) > 8 and abs(h.signal) > 5 and trend * h.signal > 0
            delta = feedback = changed = 0.0
            if activate:
                actual = own.get_group(h.hour)
                raw = engine.arrays(actual)
                grid = engine.normalize_prices(
                    *market.get_group(h.hour)[engine.CURVES].to_numpy().T
                )
                fills = (
                    actual.groupby("side")
                    .filled_mw.sum()
                    .reindex(["buy", "sell"], fill_value=0)
                )
                residual, _ = engine.validate_reinsertion(
                    grid, raw, h.native_clear, fills
                )
                order = book(
                    raw,
                    h.native_center,
                    np.sign(h.signal),
                    caps["price_floor_eur_mwh"],
                    caps["price_cap_eur_mwh"],
                )
                clear, (b0, b1), (s0, s1) = engine.fill_bounds(residual, order)
                if (b1 - b0) + (s1 - s0) > 0.00201:
                    raise ValueError("Ambiguous queue")
                net = b0 - s0
                delta = net * (h.settle - clear) - h.native
                changed = abs(net - h.native_net)
                feedback = delta - 0.01843 * net * (net - h.native_net)
            rows.append(
                (
                    name,
                    h.hour,
                    len(previous),
                    trend,
                    h.signal,
                    h.settle - h.native_clear,
                    activate,
                    delta,
                    feedback,
                    changed,
                )
            )
    return pd.DataFrame(
        rows,
        columns="day hour previous_count trend signal realised_spread triggered raw feedback changed".split(),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("engine", "verified", "ledger", "inputs", "gates", "curves", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.engine))
    import score_wider_phase as engine

    with sqlite3.connect(args.ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        replay(args, engine, db).to_csv(args.output, index=False, float_format="%.6f")
