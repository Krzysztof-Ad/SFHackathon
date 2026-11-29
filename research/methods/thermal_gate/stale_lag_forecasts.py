"""Reconstruct paired V3 forecasts with monthly fits. Run with f0b3bba installed."""

import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from sfhackathon import strategy as v3
from sfhackathon.live import LiveMarketStore, STATE


def load_inputs():
    """Read archive and cached live features with the pinned release's field mappings."""
    archive = next(path for path in v3.CACHE.iterdir() if (path / "prices_hourly").exists())
    history = v3.indexed(pd.read_parquet(archive / "prices_hourly"))
    with sqlite3.connect((STATE / "ledger.sqlite3").as_uri() + "?mode=ro", uri=True) as db:
        # Bypass store initialization because it starts a writable live connection.
        store = object.__new__(LiveMarketStore)
        store._db, store._history = db, history
        store._base_commodities = v3.load_commodities(archive)
        store._base_revisions = v3.load_revisions(archive)
        commodities = store._load_commodities_from_db()
        revisions = store._load_revisions_from_db()
        live = store._load_live_from_db()
    combined = pd.concat([history, live], sort=False)
    combined = combined[~combined.index.duplicated(keep="last")].sort_index()
    return v3.attach_revisions(v3.attach_commodities(combined, commodities), revisions)


def forecasts(combined):
    """Hold each monthly fit fixed and vary only the D−1 context available to inference."""
    rows = []
    day_length = pd.Timedelta(days=1)
    half_day = pd.Timedelta(hours=12)
    actuals = [v3.SETTLE, "demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"]
    for month in pd.date_range("2025-08-01", "2026-01-01", freq="MS", tz="UTC"):
        train = combined.loc[combined.index + pd.Timedelta(hours=1) <= month - half_day]
        model = v3.fit_settlement(train.dropna(subset=[v3.CLEAR, v3.SETTLE]))
        for day in pd.date_range(month, month + pd.offsets.MonthBegin(), inclusive="left"):
            if day > pd.Timestamp("2026-01-22", tz="UTC"):
                break
            outlook = combined.loc[(combined.index >= day) & (combined.index < day + day_length)]
            if len(outlook) != 24:
                continue
            fresh = combined.loc[combined.index < day].copy()
            fresh.loc[fresh.index >= day - half_day, actuals] = np.nan
            stale = combined.loc[combined.index < day - day_length]
            da_fresh, sp_fresh, _ = v3.predict_components(model, outlook, history_context=fresh)
            da_stale, sp_stale, _ = v3.predict_components(model, outlook, history_context=stale)
            rows.append(pd.DataFrame({
                "da_fresh": da_fresh, "sp_fresh": sp_fresh,
                "da_stale": da_stale, "sp_stale": sp_stale,
            }, index=outlook.index))
    return pd.concat(rows)


if __name__ == "__main__":
    forecasts(load_inputs()).to_parquet(Path(sys.argv[1]))
