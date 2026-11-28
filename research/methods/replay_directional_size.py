"""Compare full-size V3 with two directional MW rules on the same released auction curves."""

import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from replay_bid_size import benchmark_hours, cash


def released_prices(ledger):
    """Return a UTC daily clearing mean only where all 24 official hourly prices agree across rows."""
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        prices = {}
        for (raw,) in db.execute("SELECT data FROM results WHERE complete=1"):
            result = json.loads(raw)
            if result and not result.get("voided_by"):
                for order in result["orders"]:
                    price = order.get("day_ahead_price_eur_mwh")
                    if price is None or not np.isfinite(price):
                        continue
                    hour = pd.Timestamp(order["delivery_utc"])
                    if prices.setdefault(hour, price) != price:
                        raise ValueError(f"Conflicting official prices for {hour}")
    hourly = pd.Series(prices).sort_index().resample("D")
    return hourly.mean().where(hourly.count().eq(24))


def gate_signals(directory, start, stop):
    """Read hourly model signals from reconstructed or predeadline captured books."""
    parts = []
    for day in pd.date_range(start, stop, tz="UTC", inclusive="left"):
        path = directory / f"forward-{day.date()}.parquet"
        if path.exists():
            receipt = json.loads(path.with_suffix(".json").read_text())
            if (
                hashlib.sha256(path.read_bytes()).hexdigest() != receipt["price_sha256"]
                or pd.Timestamp(receipt["server_after_book"])
                >= pd.Timestamp(receipt["deadline"])
                or pd.Timestamp(receipt["gate"]) != day - pd.Timedelta(hours=12)
            ):
                raise ValueError(f"Invalid capture on {day.date()}")
        else:
            path = directory / "reconstructed.parquet"
        data = pd.read_parquet(path, columns=["sp4", "trail", "trail_hours"])
        parts.append(data.reindex(pd.date_range(day, periods=24, freq="h")))
    return pd.concat(parts)


def compare(ledger, trials, directory, start, stop, clear_book, remove_team):
    """Apply trend/forecast agreement, its matched-size control, and the full V3 benchmark."""
    prices = released_prices(ledger)
    trend = prices.shift(2) - prices.shift(3)
    forecasts = gate_signals(directory, start, stop)
    rows = []
    for hour, grid, bid, ask, buy, sell in benchmark_hours(
        ledger, trials, directory, start, stop, remove_team
    ):
        f = forecasts.loc[hour]

        books = [("v3", "full", 0, 20, 20)]
        for rule, signal in (
            ("released_spread", f.trail if f.trail_hours == 24 else np.nan),
            ("clearing_trend", trend.get(hour.normalize(), np.nan)),
        ):
            direction = (
                np.sign(signal)
                if np.isfinite(signal) and np.sign(signal) == np.sign(f.sp4)
                else 0
            )
            b, s = (
                (20, 10) if direction > 0 else (10, 20) if direction < 0 else (20, 20)
            )
            books.append((rule, "directional", direction, b, s))
            books.append((rule, "symmetric", direction, (b + s) / 2, (b + s) / 2))
        for rule, mode, direction, buy_mw, sell_mw in books:
            result = cash(grid, bid, ask, buy_mw, sell_mw, buy, sell, clear_book)
            rows.append((hour, rule, mode, direction, *result))
    return pd.DataFrame(
        rows,
        columns=["hour", "rule", "mode", "direction", "filled", "pnl", "feedback_pnl"],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("thermal_source", type=Path)
    p.add_argument("curve_directory", type=Path)
    p.add_argument("start", type=pd.Timestamp)
    p.add_argument("stop", type=pd.Timestamp)
    p.add_argument(
        "--state", type=Path, default=Path.home() / ".local/state/sfhackathon/live"
    )
    args = p.parse_args()
    sys.path.insert(0, str(args.thermal_source / "research/methods/thermal_gate"))
    from auction import clear_book, remove_team

    x = compare(
        args.state / "ledger.sqlite3",
        args.state / "trials",
        args.curve_directory,
        args.start.date(),
        args.stop.date(),
        clear_book,
        remove_team,
    )
    day = x.hour.dt.normalize()
    daily = x.groupby(["rule", "mode", day]).pnl.sum().unstack([0, 1])
    summary = x.groupby(["rule", "mode"])[["filled", "pnl", "feedback_pnl"]].sum()
    summary["worst_day"] = daily.min()
    summary["winning_days_vs_v3"] = (
        daily.sub(daily[("v3", "full")], axis=0).gt(0.01).sum()
    )
    lift = daily.sub(daily[("v3", "full")], axis=0)
    summary["tied_days_vs_v3"] = lift.abs().le(0.01).sum()
    summary["gain_excluding_best_two"] = lift.sum() - lift.apply(
        lambda x: x.nlargest(2).sum()
    )
    print(summary.round(2).to_string())
    print(
        x[x["mode"] == "directional"].groupby(["rule", "direction"]).size().to_string()
    )
