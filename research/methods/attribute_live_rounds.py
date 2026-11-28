"""Attribute complete live books to mean position, changes of daily direction and hourly selection."""

import argparse
import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd


def hourly_results(ledger, start, stop):
    """Read released nonvoid official books for all UTC hours in the requested half-open dates."""
    records = []
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for (raw,) in db.execute("SELECT data FROM results WHERE complete=1"):
            r = json.loads(raw)
            if not r or r.get("voided_by"):
                continue
            for order in r["orders"]:
                h = pd.Timestamp(order["delivery_utc"])
                if not start <= h < stop:
                    continue
                if not order["pnl_available"] or order["filled_mw"] is None:
                    raise ValueError(f"Incomplete settlement at {h}")
                side = order["side"]
                qty = order["filled_mw"]
                records.append(
                    (
                        h,
                        side,
                        qty,
                        order["pnl_eur"],
                        order["day_ahead_price_eur_mwh"],
                        order["realised_price_eur_mwh"],
                        order["price_eur_mwh"],
                    )
                )
    orders = pd.DataFrame(
        records,
        columns=["hour", "side", "mwh", "cash", "clearing", "settlement", "limit"],
    )
    by = orders.groupby("hour")
    levels = orders.pivot_table(
        index="hour", columns="side", values="limit", aggfunc={"limit": "median"}
    )
    prices = by[["clearing", "settlement"]].first()
    if not by[["clearing", "settlement"]].nunique().eq(1).all().all():
        raise ValueError("Rows disagree on settlement or clearing")
    prices["spread"] = prices.settlement - prices.clearing
    prices["quote_mid"] = (levels.buy + levels.sell) / 2
    for side in ("buy", "sell"):
        fills = orders[orders.side == side].groupby("hour")[["mwh", "cash"]].sum()
        prices[[side + "_mwh", side + "_cash"]] = fills.reindex(
            prices.index, fill_value=0
        )
    prices["net"] = prices.buy_mwh - prices.sell_mwh
    prices["pnl"] = prices.buy_cash + prices.sell_cash
    if not prices.index.equals(pd.date_range(start, stop, freq="h", inclusive="left")):
        raise ValueError("Results do not contain every requested settled hour")
    if not np.allclose(prices.pnl, prices.net * prices.spread, rtol=0, atol=0.25):
        raise ValueError(
            "Official cash does not reconcile with signed fills and spread"
        )
    return prices


def attribute(x):
    """Decompose actual EUR over whole UTC days, allowing fills to vary across days and hours."""
    daily = x.groupby(x.index.normalize())
    q = daily.net.transform("mean")
    s = daily.spread.transform("mean")
    values = pd.Series(
        {
            "cash": x.pnl.sum(),
            "buy_mwh": x.buy_mwh.sum(),
            "sell_mwh": x.sell_mwh.sum(),
            "buy_cash": x.buy_cash.sum(),
            "sell_cash": x.sell_cash.sum(),
            "mean_spread": x.spread.mean(),
            "constant_position": x.net.mean() * x.spread.sum(),
            "daily_position_changes": (
                (q - x.net.mean()) * (s - x.spread.mean())
            ).sum(),
            "hourly_selection": ((x.net - q) * (x.spread - s)).sum(),
        }
    )
    return values


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("start", type=str)
    p.add_argument("stop", type=str)
    p.add_argument(
        "--ledger",
        type=Path,
        default=Path.home() / ".local/state/sfhackathon/live/ledger.sqlite3",
    )
    a = p.parse_args()
    x = hourly_results(
        a.ledger, pd.Timestamp(a.start, tz="UTC"), pd.Timestamp(a.stop, tz="UTC")
    )
    print(attribute(x).round(2).to_string())
    print(
        x.groupby(x.index.date)
        .agg(
            buy=("buy_mwh", "sum"),
            sell=("sell_mwh", "sum"),
            buy_pnl=("buy_cash", "sum"),
            sell_pnl=("sell_cash", "sum"),
            spread=("spread", "mean"),
            quote_mid=("quote_mid", "mean"),
            clearing=("clearing", "mean"),
            settlement=("settlement", "mean"),
            cash=("pnl", "sum"),
        )
        .round(2)
        .to_string()
    )
