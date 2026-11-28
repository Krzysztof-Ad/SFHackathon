"""Re-clear the recorded ten-rung V3 book at multiple sizes and measure own auction impact."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd


def measure(ledger, curves, start, stop, auction):
    """Return per-hour V3 cash, fills and entry impact at fixed prices on complete 60 MW rounds."""
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        rows = db.execute(
            """
            SELECT payload,evidence,data FROM rounds JOIN results USING(round_id)
            WHERE rounds.state='accepted' AND results.complete=1
            AND substr(json_extract(payload,'$.orders[0].delivery_utc'),1,10)>=?
            AND substr(json_extract(payload,'$.orders[0].delivery_utc'),1,10)<?
            AND json_extract(data,'$.voided_by') IS NULL
        """,
            (str(start), str(stop)),
        ).fetchall()
    records = []
    for request, receipt, raw in rows:
        orders = auction.order_frame(json.loads(request)["orders"])
        result = json.loads(raw)
        original = auction.order_frame(result["orders"])
        receipt = json.loads(receipt)
        if (
            len(orders) != 480
            or not orders.volume_mw.eq(6).all()
            or result["revision"] != receipt["revision"]
            or not original.pnl_available.all()
            or auction.keys(orders) != auction.keys(original)
        ):
            raise ValueError("Expected a complete accepted native 60 MW book")
        d = orders.delivery_utc.min().date()
        levels = pd.read_parquet(
            curves / f"curves-{d}-{d + pd.Timedelta(days=1)}.parquet"
        ).groupby("delivery_utc")
        for h, group in original.groupby("delivery_utc"):
            market = auction.normalize_prices(
                *levels.get_group(h)[auction.CURVES].to_numpy().T
            )
            book = auction.arrays(group)
            fills = group.groupby("side").filled_mw.sum()
            clearing = group.day_ahead_price_eur_mwh.iloc[0]
            settlement = group.realised_price_eur_mwh.iloc[0]
            residual, _ = auction.validate_reinsertion(
                market, book, clearing, (fills.buy, fills.sell)
            )
            no_team, _ = auction.cross(residual)
            actual = fills.buy - fills.sell
            for size in (20, 40, 60, 120, 180):
                bids, asks, bv, sv = book
                # Distribute the exact cap in integer kW, on the same ten prices on each side.
                hypothetical = (bids, asks, bv * (size / 60), sv * (size / 60))
                price, buy, sell = auction.fill_bounds(residual, hypothetical)
                if size == 60:
                    bought, sold = fills.buy, fills.sell
                else:
                    bought, sold = buy[0], sell[0]
                net = bought - sold
                pnl = net * (settlement - price)
                # Rounding in the API can affect equality priority, so publish a P&L interval.
                edges = [
                    q * (settlement - price)
                    for q in (buy[0] - sell[1], buy[1] - sell[0])
                ]
                records.append(
                    (
                        h,
                        size,
                        bought + sold,
                        pnl,
                        min(edges),
                        max(edges),
                        net * (price - no_team),
                        pnl - 0.0187 * net * (net - actual),
                        pnl - 0.0374 * net * (net - actual),
                    )
                )
    x = pd.DataFrame(
        records,
        columns=[
            "hour",
            "size",
            "mwh",
            "pnl",
            "tie_low",
            "tie_high",
            "own_entry_cost",
            "feedback_1x",
            "feedback_2x",
        ],
    )
    expected = pd.date_range(start, stop, inclusive="left", freq="h", tz="UTC")
    if (
        x.empty
        or not pd.DatetimeIndex(sorted(x.hour.unique())).equals(expected)
        or x.duplicated(["hour", "size"]).any()
    ):
        raise ValueError("Missing or duplicated released hour in target range")
    return x


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("allocation_source", type=Path)
    p.add_argument("curves", type=Path)
    p.add_argument("start", type=pd.Timestamp)
    p.add_argument("stop", type=pd.Timestamp)
    p.add_argument(
        "--ledger",
        type=Path,
        default=Path.home() / ".local/state/sfhackathon/live/ledger.sqlite3",
    )
    a = p.parse_args()
    sys.path.insert(0, str(a.allocation_source / "research/methods"))
    import score_wider_phase as auction

    x = measure(a.ledger, a.curves, a.start.date(), a.stop.date(), auction)
    t = x.groupby("size")[
        [
            "mwh",
            "pnl",
            "own_entry_cost",
            "feedback_1x",
            "feedback_2x",
            "tie_low",
            "tie_high",
        ]
    ].sum()
    daily = x.groupby([x.hour.dt.date, "size"]).pnl.sum().unstack()
    t["worst_day"] = daily.min()
    t["entry_cost_per_mwh"] = t.own_entry_cost / t.mwh
    print(t.round(2).to_string())
