"""Extend the supplied stale-history reconstruction to a complete month with pinned V3."""

import argparse
import sqlite3
from pathlib import Path

import pandas as pd
from sfhackathon import strategy as model
from sfhackathon.live import LiveMarketStore, STATE
from threadpoolctl import threadpool_limits


def predict_month(first, output):
    """Fit at the month's first gate, predict held-out deliveries, and exclude D−1 outcomes from lags."""
    archive = next(p for p in model.CACHE.iterdir() if (p / "prices_hourly").exists())
    history = model.indexed(pd.read_parquet(archive / "prices_hourly"))
    with sqlite3.connect(
        (STATE / "ledger.sqlite3").as_uri() + "?mode=ro", uri=True
    ) as db:
        store = object.__new__(LiveMarketStore)
        store._db, store._history = db, history
        store._base_commodities = model.load_commodities(archive)
        store._base_revisions = model.load_revisions(archive)
        live = store._load_live_from_db()
        combined = pd.concat([history, live])
        combined = combined[~combined.index.duplicated(keep="last")].sort_index()
        combined = model.attach_revisions(
            model.attach_commodities(combined, store._load_commodities_from_db()),
            store._load_revisions_from_db(),
        )
    day0 = pd.Timestamp(first, tz="UTC")
    train = combined[
        combined.index + pd.Timedelta(hours=1) <= day0 - pd.Timedelta(hours=12)
    ].dropna(subset=[model.CLEAR, model.SETTLE])
    fit = model.fit_settlement(train)
    forecasts = []
    for day in pd.date_range(
        day0, day0 + pd.offsets.MonthBegin(1), freq="D", inclusive="left"
    ):
        target = combined.loc[
            (combined.index >= day) & (combined.index < day + pd.Timedelta(days=1))
        ]
        if len(target) != 24:
            continue
        target = target.drop(
            columns=[
                model.CLEAR,
                model.SETTLE,
                "demand_mw",
                "wind_mw",
                "solar_mw",
                "thermal_available_mw",
            ],
            errors="ignore",
        )
        prior = combined.loc[combined.index < day - pd.Timedelta(days=1)]
        da, sp, _ = model.predict_components(fit, target, history_context=prior)
        forecasts.append(
            pd.DataFrame({"da_stale": da, "sp_stale": sp}, index=target.index)
        )
    pd.concat(forecasts).to_parquet(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("month")
    p.add_argument("output", type=Path)
    a = p.parse_args()
    with threadpool_limits(1):
        predict_month(a.month, a.output)
