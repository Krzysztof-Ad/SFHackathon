"""Summarize released own books and their same-day aggregate auction curves."""

from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

SNAPSHOTS = Path(__file__).with_name("snapshots")
LEDGER = Path.home() / ".local/state/sfhackathon/live/ledger.sqlite3"
CUTOFF = "2025-03-15"
SIDE_CAP_MW = 20.0  # Opening and 60-second phases per organizer v0.4.9.


def released_books():
    """Load accepted own order results with released fills and matched market, through cutoff."""
    with sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True) as db:
        return pd.read_sql_query(
            """
            SELECT m.delivery_utc, m.delivery_day, m.day_ahead, m.settlement,
                   json_extract(o.value, '$.side') AS side,
                   json_extract(o.value, '$.price_eur_mwh') AS limit_price,
                   json_extract(o.value, '$.volume_mw') AS submitted,
                   json_extract(o.value, '$.filled_mw') AS filled,
                   json_extract(o.value, '$.pnl_eur') AS pnl
            FROM results r CROSS JOIN json_each(r.data, '$.orders') o
            CROSS JOIN live_market m
            WHERE m.delivery_day BETWEEN '2025-01-01' AND ?
                AND m.delivery_utc = replace(json_extract(o.value, '$.delivery_utc'), ' ', 'T')
                AND r.complete = 1 AND m.realised_available = 1
                AND m.voided_by IS NULL AND json_extract(r.data, '$.voided_by') IS NULL
                AND json_extract(o.value, '$.pnl_available') = 1
            """,
            db, params=(CUTOFF,),
        )


def clear(prices, supply, demand):
    """Return the first crossing price, accounting for demand strictly above each breakpoint."""
    crossing = np.flatnonzero(supply + 1e-7 >= np.r_[demand[1:], 0])
    return prices[crossing[0]] if len(crossing) else np.nan


def curve_comparison(orders):
    """Compare own and aggregate MW and estimates of clearing without the own book."""
    curve_rows = []
    for path in sorted(SNAPSHOTS.glob("curves-2025-03-*.parquet")):
        if path.stem.removeprefix("curves-") <= CUTOFF:
            curve_rows.append(pd.read_parquet(path))
    if curve_rows:
        curves = pd.concat(curve_rows)
    else:
        curves = pd.read_parquet(SNAPSHOTS / "curves.parquet")
        keep = curves.delivery_utc.dt.strftime("%Y-%m-%d").between("2025-03-06", CUTOFF)
        curves = curves.loc[keep]
    orders = orders.assign(delivery_utc=pd.to_datetime(orders.delivery_utc, utc=True))
    own_books = dict(tuple(orders.groupby("delivery_utc")))
    rows = []
    for hour, curve in curves.groupby("delivery_utc"):
        book = own_books[hour]
        curve = curve.sort_values("price_eur_mwh")
        prices = curve.price_eur_mwh.to_numpy()
        supply = curve.cumulative_supply_mw.to_numpy()
        demand = curve.cumulative_demand_mw.to_numpy()
        own_supply = np.zeros(len(prices))
        own_demand = np.zeros(len(prices))
        matched = True
        for order in book.itertuples():
            limit = round(order.limit_price, 4)
            matched &= limit in prices
            if order.side == "buy":
                own_demand += order.submitted * (prices <= limit)
            else:
                own_supply += order.submitted * (prices >= limit)
        other_supply = supply - own_supply
        other_demand = demand - own_demand
        # Remove candidate prices that only carried own orders.
        keep = (np.diff(other_supply, prepend=0) > 0.0005) | (
            -np.diff(other_demand, append=0) > 0.0005
        )
        replay = clear(prices, supply, demand)
        without_own = clear(prices[keep], other_supply[keep], other_demand[keep])
        actual = book.day_ahead.iloc[0]
        rows.append({
            "matched_limits": matched,
            "reproduced_clear": abs(replay - actual) <= 0.000051,
            "own_change": actual - without_own,
            "aggregate_buy": demand[0],
            "aggregate_sell": supply[-1],
            "largest_buy_step": (-np.diff(demand, append=0)).max(),
            "largest_sell_step": np.diff(supply, prepend=0).max(),
            "own_buy_share_pct": 100 * own_demand[0] / demand[0],
            "own_sell_share_pct": 100 * own_supply[-1] / supply[-1],
            "max_buy_at_one_price": (-np.diff(other_demand, append=0)).max(),
            "max_sell_at_one_price": np.diff(other_supply, prepend=0).max(),
        })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    orders = released_books()
    orders["signed_spread"] = (orders.settlement - orders.day_ahead) * orders.side.map(
        {"buy": 1, "sell": -1}
    )
    orders["has_fill"] = orders.filled > 0
    orders["partial"] = orders.has_fill & (orders.filled < orders.submitted - 1e-7)
    orders["month"] = orders.delivery_day.str[:7]
    orders["in_day"] = pd.to_datetime(orders.delivery_utc, utc=True).dt.hour
    print(orders.groupby("month").agg(
        days=("delivery_day", "nunique"), orders=("side", "size"),
        hours=("delivery_utc", "nunique"), submitted=("submitted", "sum"),
        filled=("filled", "sum"), filled_rows=("has_fill", "sum"),
        partial_rows=("partial", "sum"), pnl=("pnl", "sum"),
    ).to_string())
    print(orders.groupby(["month", "side"]).agg(
        rows=("side", "size"), submitted=("submitted", "sum"),
        filled=("filled", "sum"), pnl=("pnl", "sum"),
    ).to_string())
    print(orders.groupby(["month", "side", "has_fill"]).signed_spread.agg(
        ["count", "mean", "median", lambda spread: (spread > 0).mean()]
    ).to_string())
    side_mw = orders.groupby(["month", "delivery_utc", "side"]).submitted.sum()
    print(side_mw.groupby("month").describe().to_string())
    print("At-cap hour-sides:", (side_mw >= SIDE_CAP_MW - 1e-7).groupby("month").sum())
    print("Monthly volume and rounded limit quantiles by side")
    print(orders.groupby(["month", "side"])[["submitted", "limit_price"]]
          .quantile([0, 0.5, 1]).round(4).to_string())
    daily_pnl = orders.groupby(["month", "delivery_day"]).pnl.sum()
    print(daily_pnl.groupby("month").agg(["min", "max", "median"]).to_string())
    print("Top three signed PnL days within month")
    print(daily_pnl.groupby("month", group_keys=False).nlargest(3).to_string())
    print("PnL and fill concentration by 6-hour UTC block")
    print(orders.groupby(["month", orders.in_day // 6]).agg(
        filled=("filled", "sum"), pnl=("pnl", "sum")
    ).to_string())
    comparison = curve_comparison(orders)
    print(comparison.describe(percentiles=[0.05, 0.5, 0.95]).to_string())
    replayable = comparison.matched_limits & comparison.reproduced_clear
    changes = comparison.loc[replayable, "own_change"].abs()
    print(f"Matched own limits: {comparison.matched_limits.sum()}/{len(comparison)}")
    print(f"Reproduced clearing: {comparison.reproduced_clear.sum()}/{len(comparison)}")
    print(f"Both: {replayable.sum()}, change above rounding: {(changes > 0.000051).sum()}")
    print(changes.describe(percentiles=[0.5, 0.9, 0.95]).to_string())
    print("Signed changes by direction beyond rounding")
    signed_changes = comparison.loc[replayable & (comparison.own_change.abs() > 0.000051),
                                    "own_change"]
    print(signed_changes.groupby(np.sign(signed_changes)).agg(["count", "min", "max"]))
