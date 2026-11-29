"""Measure the cost of reducing every sell order at fixed published settlement."""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd


def grade(engine, db, curves, first, last):
    """Re-clear the actual book at half and zero sell volume for each requested UTC hour."""
    hours = pd.date_range(first, last, freq="h", inclusive="left")
    rows = []
    for day in hours.normalize().unique():
        date = str(day.date())
        result = db.execute(
            "SELECT data FROM results WHERE complete=1 AND "
            "substr(json_extract(data, '$.orders[0].delivery_utc'),1,10)=?",
            (date,),
        ).fetchall()
        active = [r for (raw,) in result if not (r := json.loads(raw)).get("voided_by")]
        if len(active) != 1:
            raise ValueError(f"Expected one released settlement on {date}")
        actual = engine.order_frame(active[0]["orders"])
        filename = f"curves-{date}-{(day + pd.Timedelta(days=1)).date()}.parquet"
        markets = pd.read_parquet(curves / filename).groupby("delivery_utc")
        for hour, orders in actual.groupby("delivery_utc"):
            if not first <= hour < last:
                continue
            prices = orders.iloc[0]
            fills = orders.groupby("side").filled_mw.sum().reindex(["buy", "sell"], fill_value=0)
            market = engine.normalize_prices(*markets.get_group(hour)[engine.CURVES].to_numpy().T)
            original = engine.arrays(orders)
            residual, _ = engine.validate_reinsertion(
                market, original, prices.day_ahead_price_eur_mwh, tuple(fills)
            )
            bid, ask, buys, sells = original
            for fraction in (0.5, 0.0):
                keep = sells * fraction > 0
                candidate = (bid, ask[keep], buys, fraction * sells[keep])
                price, (b0, b1), (s0, s1) = engine.fill_bounds(residual, candidate)
                spread = prices.realised_price_eur_mwh - price
                cash = (b0 - s0) * spread
                low, high = sorted([(b0 - s1) * spread, (b1 - s0) * spread])
                original_cash = orders.pnl_eur.sum()
                changed = abs(b0 - s0 - (fills.buy - fills.sell))
                rows.append((hour, fraction, original_cash, cash, low, high, changed))
    out = pd.DataFrame(rows, columns=[
        "hour", "sell_fraction", "actual_cash", "paper_cash", "low_cash", "high_cash", "changed_net_mwh"
    ])
    for _, block in out.groupby("sell_fraction"):
        if not pd.DatetimeIndex(block.hour).equals(hours):
            raise ValueError("Incomplete hourly coverage")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("engine_dir", "ledger", "curve_dir", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("start")
    parser.add_argument("end")
    args = parser.parse_args()
    sys.path.insert(0, str(args.engine_dir))
    import score_wider_phase
    with sqlite3.connect(args.ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        result = grade(score_wider_phase, db, args.curve_dir,
                       pd.Timestamp(args.start, tz="UTC"), pd.Timestamp(args.end, tz="UTC"))
    result.to_parquet(args.output, index=False)
