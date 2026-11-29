"""Offline gate panel for the independent November market experiment."""

import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd


ARCHIVE_SHA256 = "bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f"
HISTORY = Path.home() / ".cache/sfhackathon/history" / ARCHIVE_SHA256
LEDGER = Path.home() / ".local/state/sfhackathon/live/ledger.sqlite3"
LABELS = ["day_ahead_price_eur_mwh", "realised_price_eur_mwh", "spread_eur_mwh",
          "demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"]
OUTLOOK = [f"{tech}_forecaster_{p}" for tech in ("load", "solar", "wind") for p in range(1, 5)]
OUTLOOK += ["thermal_announced_mw", "wind_installed_mw", "solar_installed_mw"]


def historical_panel():
    """Read organizer hourly gate outlooks, delivery-specific quotes, and separate outcome columns."""
    frame = pd.read_parquet(HISTORY / "prices_hourly").set_index("delivery_utc").sort_index()
    quotes = pd.read_parquet(HISTORY / "commodity_quotes")
    eligible = quotes.trade_date <= quotes.delivery_date - pd.Timedelta(hours=12)
    latest = quotes[eligible].sort_values("trade_date").drop_duplicates(["commodity", "delivery_date"], keep="last")
    costs = latest.pivot(index="delivery_date", columns="commodity", values="price")
    return frame[OUTLOOK + LABELS].join(costs, on=frame.index.normalize()).drop(columns="key_0", errors="ignore")


def live_panel():
    """Return a consistent read-only snapshot of gated outlooks, eligible quotes, and released marks."""
    with sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True) as db:
        db.execute("BEGIN")
        rows = pd.read_sql_query("SELECT * FROM live_market WHERE voided_by IS NULL", db)
        quotes = pd.read_sql_query("SELECT * FROM live_commodities", db)
    outlook = pd.DataFrame.from_records([json.loads(row) for row in rows.outlook_json])
    outlook = outlook.reindex(columns=OUTLOOK)
    frame = pd.concat([outlook, rows], axis=1).set_index(pd.to_datetime(rows.delivery_utc, utc=True)).sort_index()
    frame = frame.rename(columns={"day_ahead": LABELS[0], "settlement": LABELS[1]})
    frame.loc[~frame.realised_available.astype(bool), [LABELS[1], *LABELS[3:]]] = np.nan
    frame[LABELS[2]] = frame[LABELS[1]] - frame[LABELS[0]]
    quotes["delivery_date"] = pd.to_datetime(quotes.delivery_date, utc=True)
    eligible = pd.to_datetime(quotes.trade_date, utc=True) <= quotes.delivery_date - pd.Timedelta(hours=12)
    costs = quotes[eligible].pivot(index="delivery_date", columns="commodity", values="price")
    return frame[OUTLOOK + LABELS].join(costs, on=frame.index.normalize()).drop(columns="key_0", errors="ignore")


def gate_features(frame):
    """Build predictors from opening outlooks, gate quotes and already completed hourly outcomes."""
    features = frame[OUTLOOK + ["gas", "coal", "co2"]].copy()
    for field in LABELS:
        # Two calendar days ensures every source hour has finished before the gate.
        features[f"lag48_{field}"] = frame[field].shift(freq="48h").reindex(frame.index)
    for tech, actual in [("load", "demand_mw"), ("wind", "wind_mw"), ("solar", "solar_mw")]:
        providers = [f"{tech}_forecaster_{i}" for i in range(1, 5)]
        error = frame[actual] - frame[providers].mean(axis=1)
        # Latest 24 finished products at the gate, measured once per delivery day.
        end = frame.index.normalize() - pd.Timedelta(hours=13)
        features[f"recent_{tech}_error"] = error.rolling("24h", min_periods=12).mean().reindex(end).to_numpy()
    return features


def forecast_revisions(raw):
    """Return hourly MW revisions between matched provider runs, with four quarters per run."""
    delivery = pd.to_datetime(raw.value_date_utc, utc=True)
    issue = pd.to_datetime(raw.create_date_utc, utc=True)
    age = (delivery.dt.normalize() - pd.Timedelta(hours=12) - issue).dt.total_seconds() / 3600
    hourly = raw.assign(hour=delivery.dt.floor("h"), age=age)
    hourly = hourly[hourly.age.isin([1, 9, 17])]
    grouped = hourly.groupby(["hour", "technology", "forecaster", "age"]).value_mw.agg(["mean", "count"])
    means = grouped["mean"].where(grouped["count"] == 4).unstack("age").reindex(columns=[1, 9, 17])
    offsets = {}
    for age in (9, 17):
        diff = (means[1] - means[age]).groupby(["hour", "technology"]).mean().unstack()
        offsets.update({f"rev_{tech}_{age}": diff[tech] for tech in diff})
    return pd.DataFrame(offsets)
