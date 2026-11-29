"""Attribute our settled cash on high-premium days to filled buys and sells."""

import argparse
import json
import sqlite3
from pathlib import Path

import pandas as pd


def attribute(ledger, first, last):
    """Return hourly cash for complete noon windows ending on the supplied UTC dates."""
    start = pd.Timestamp(first, tz="UTC") - pd.Timedelta(hours=12)
    end = pd.Timestamp(last, tz="UTC") + pd.Timedelta(hours=12)
    hours = pd.date_range(start, end, freq="h", inclusive="left")
    rows = []
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        results = db.execute(
            "SELECT data FROM results WHERE "
            "substr(json_extract(data, '$.orders[0].delivery_utc'), 1, 10) BETWEEN ? AND ?",
            (str(start.date()), str(end.date())),
        )
        for (raw,) in results:
            result = json.loads(raw)
            if result.get("voided_by"):
                continue
            for order in result["orders"]:
                t = pd.Timestamp(order["delivery_utc"])
                if start <= t < end and order["pnl_available"]:
                    spread = order["realised_price_eur_mwh"] - order["day_ahead_price_eur_mwh"]
                    rows.append((
                        t, result["round_id"], spread, order["side"],
                        order["filled_mw"], order["pnl_eur"],
                    ))
    data = pd.DataFrame(rows, columns=["hour", "round", "spread", "side", "mwh", "cash"])
    hourly = data.groupby("hour")
    if not hourly.size().index.equals(hours):
        raise ValueError("Missing official hourly results")
    if hourly[["round", "spread"]].nunique().ne(1).any().any():
        raise ValueError("Missing or inconsistent official hourly results")
    out = data.groupby(["hour", "side"])[["cash", "mwh"]].sum().unstack(fill_value=0)
    out.columns = [f"{side}_{measure}" for measure, side in out.columns]
    out["spread"] = hourly.spread.first()
    out["net_mwh"] = out.buy_mwh - out.sell_mwh
    if (out.net_mwh * out.spread - out.buy_cash - out.sell_cash).abs().max() > 0.25:
        raise ValueError("Filled volume times spread does not reconcile to official hourly P&L")
    window = (out.index - pd.Timedelta(hours=12)).floor("D") + pd.Timedelta(hours=36)
    out["window_mean_spread"] = out.spread.groupby(window).transform("mean")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("first", help="First scoreboard cutoff, YYYY-MM-DD")
    parser.add_argument("last", help="Last scoreboard cutoff, YYYY-MM-DD")
    args = parser.parse_args()
    frame = attribute(args.ledger, args.first, args.last)
    high = frame[frame.window_mean_spread > 10].copy()
    high["count"] = 1
    high["flat_hours"] = high.net_mwh.abs().lt(0.0001)
    high["short_hours"] = high.net_mwh.lt(-0.0001)
    columns = ["count", "flat_hours", "short_hours", "buy_mwh", "sell_mwh", "buy_cash", "sell_cash"]
    high["utc_start_hour"] = high.index.hour // 6 * 6
    high["positive_hourly_spread"] = high.spread.gt(0)
    print(high.groupby(["utc_start_hour", "positive_hourly_spread"])[columns].sum().round(2).to_string())
