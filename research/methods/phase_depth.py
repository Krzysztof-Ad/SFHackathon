"""Measure released auction depth and physical-law residuals before and after a phase change."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def entry(prices, supply, demand_above, net):
    """Find the uniform clearing price when extra marketable rivals buy net MW."""
    crossings = np.flatnonzero(supply + max(0, -net) >= demand_above + max(0, net))
    if not len(crossings) or crossings[0] in (0, len(supply) - 1):
        raise ValueError("Shock reaches price boundary")
    return prices[crossings[0]]


def physical_marks(ledger, start, stop, law, component_errors):
    """Get released hourly spread and its residual against the frozen physical law."""
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        market = pd.read_sql_query(
            "SELECT * FROM live_market WHERE delivery_day>=? AND delivery_day<? AND voided_by IS NULL AND realised_available=1",
            db,
            params=[str(start), str(stop)],
        )
    if market.empty:
        raise ValueError("No released physical rows in the date range")
    hourly = (
        pd.json_normalize(market.outlook_json.map(json.loads))
        .drop(columns="delivery_utc", errors="ignore")
        .join(market.drop(columns="outlook_json"))
    )
    hourly.index = pd.to_datetime(hourly.delivery_utc, utc=True)
    errors = component_errors(hourly)
    if errors.isna().any().any():
        raise ValueError("Incomplete released physical components")
    hourly["physical_residual"] = (
        hourly.settlement - hourly.day_ahead - law.predict(errors)
    )
    return hourly


def measure(ledger, curves, start, stop, law, component_errors):
    """Return one row per settled hour with clearing depth and ex-post physical spread residual."""
    hourly = physical_marks(ledger, start, stop, law, component_errors)
    records = []
    for day in pd.date_range(start, stop, inclusive="left"):
        file = (
            curves
            / f"curves-{day.date()}-{(day + pd.Timedelta(days=1)).date()}.parquet"
        )
        frame = pd.read_parquet(file)
        for stamp, g in frame.groupby("delivery_utc"):
            target = hourly.loc[stamp]
            g = g.sort_values("price_eur_mwh", kind="stable").groupby(
                "price_eur_mwh", sort=True
            )
            prices = g.size().index.to_numpy()
            supply = g.cumulative_supply_mw.last().to_numpy()
            demand = g.cumulative_demand_mw.first().to_numpy()
            # At each price use demand strictly above it for the crossing, including tied ticks.
            demand_above = np.r_[demand[1:], 0.0]

            reference = entry(prices, supply, demand_above, 0)
            if abs(reference - target.day_ahead) > 0.001:
                raise ValueError(f"Official clearing mismatch at {stamp}")
            records.append(
                (
                    stamp,
                    target.physical_residual,
                    reference,
                    *(
                        abs(entry(prices, supply, demand_above, net) - reference)
                        for net in (60, -60, 240, -240)
                    ),
                )
            )
    out = (
        pd.DataFrame(
            records,
            columns=[
                "hour",
                "physical_residual",
                "clearing",
                "buy60",
                "sell60",
                "buy240",
                "sell240",
            ],
        )
        .set_index("hour")
        .sort_index()
    )
    if not out.index.equals(
        pd.date_range(start, stop, freq="h", tz="UTC", inclusive="left")
    ):
        raise ValueError("Missing or duplicate hourly data")
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("thermal_source", type=Path)
    p.add_argument("curves", type=Path)
    p.add_argument("start", type=pd.Timestamp)
    p.add_argument("stop", type=pd.Timestamp)
    p.add_argument(
        "--ledger",
        type=Path,
        default=Path.home() / ".local/state/sfhackathon/live/ledger.sqlite3",
    )
    args = p.parse_args()
    sys.path.insert(0, str(args.thermal_source / "research/methods/thermal_gate"))
    from frozen import load_model
    from physical import error

    x = measure(
        args.ledger,
        args.curves,
        args.start.date(),
        args.stop.date(),
        load_model("physical.pkl")[0],
        error,
    )
    print(len(x), "settled hours")
    print(
        x.agg(["mean", "median", lambda z: z.abs().quantile(0.9)])
        .rename(index={"<lambda>": "p90_abs"})
        .round(2)
        .to_string()
    )
