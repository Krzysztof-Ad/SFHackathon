"""Change only the MW of pinned V3's one-row limits and re-clear released competition auctions."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd


def benchmark_hours(
    ledger, trial_directory, curves_directory, start, stop, remove_team
):
    """Yield the competition curve without our orders, recorded V3 prices, and official outcomes."""
    shadows = {}
    for path in trial_directory.glob("*/*.json"):
        shadow = json.loads(path.read_text())
        shadows[shadow.get("round_id")] = shadow.get(
            "full_v3", shadow.get("orders", [])
        )
    seen = set()
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for (raw,) in db.execute("SELECT data FROM results WHERE complete=1"):
            result = json.loads(raw)
            if not result or result.get("voided_by") or len(result["orders"]) != 48:
                continue
            actual = pd.DataFrame(result["orders"])
            actual["hour"] = pd.to_datetime(actual.delivery_utc, utc=True)
            day = actual.hour.min().date()
            if not start <= day < stop:
                continue
            base = pd.DataFrame(shadows.get(result["round_id"], result["orders"]))
            if len(base) != 48:
                continue
            if result["round_id"] not in shadows and not base.volume_mw.eq(20).all():
                continue
            base["hour"] = pd.to_datetime(base.delivery_utc, utc=True)
            limits = base.pivot(index="hour", columns="side", values="price_eur_mwh")
            if not limits.index.equals(
                pd.date_range(day, periods=24, freq="h", tz="UTC")
            ):
                raise ValueError("Incomplete benchmark grid")
            curves = pd.read_parquet(
                curves_directory / f"curves-{day}-{day + pd.Timedelta(days=1)}.parquet"
            ).groupby("delivery_utc")
            for hour, orders in actual.groupby("hour"):
                orders = orders.set_index("side", verify_integrity=True)
                buy, sell = orders.loc["buy"], orders.loc["sell"]
                grid = remove_team(
                    *curves.get_group(hour)[
                        [
                            "price_eur_mwh",
                            "cumulative_supply_mw",
                            "cumulative_demand_mw",
                        ]
                    ]
                    .to_numpy()
                    .T,
                    buy,
                    sell,
                    buy.day_ahead_price_eur_mwh,
                )
                if hour in seen:
                    raise ValueError(f"Duplicate result for {hour}")
                seen.add(hour)
                yield (
                    hour,
                    grid,
                    limits.at[hour, "buy"],
                    limits.at[hour, "sell"],
                    buy,
                    sell,
                )
    expected = pd.date_range(start, stop, tz="UTC", freq="h", inclusive="left")
    if set(expected) != seen:
        missing = sorted(set(expected) - seen)
        raise ValueError(
            f"Missing benchmark hours: {missing[:3]} (total {len(missing)})"
        )


def cash(grid, bid, ask, buy_size, sell_size, buy, sell, clear_book):
    """Re-clear the two limits and return filled MWh, EUR and settlement-stressed EUR."""
    price, bf, sf = clear_book(*grid, bid, buy_size, ask, sell_size)
    net = bf - sf
    spread = buy.realised_price_eur_mwh - price
    actual_net = buy.filled_mw - sell.filled_mw
    return bf + sf, net * spread, net * (spread - 0.0187 * (net - actual_net))


def replay(
    ledger, trial_directory, curves_directory, start, stop, clear_book, remove_team
):
    """Re-clear one pair of unchanged limits per hour across the indicated MW sizes."""
    rows = []
    for hour, grid, bid, ask, buy, sell in benchmark_hours(
        ledger, trial_directory, curves_directory, start, stop, remove_team
    ):
        for size in (10, 20, 40, 60, 180):
            rows.append(
                (hour, size, *cash(grid, bid, ask, size, size, buy, sell, clear_book))
            )
    result = pd.DataFrame(
        rows, columns=["hour", "size", "filled", "pnl", "feedback_pnl"]
    )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "thermal_source", type=Path, help="Checkout of research/thermal-gate-physical"
    )
    p.add_argument("curve_directory", type=Path)
    p.add_argument("start", type=pd.Timestamp)
    p.add_argument("stop", type=pd.Timestamp)
    p.add_argument(
        "--state", type=Path, default=Path.home() / ".local/state/sfhackathon/live"
    )
    a = p.parse_args()
    sys.path.insert(0, str(a.thermal_source / "research/methods/thermal_gate"))
    from auction import clear_book, remove_team

    x = replay(
        a.state / "ledger.sqlite3",
        a.state / "trials",
        a.curve_directory,
        a.start.date(),
        a.stop.date(),
        clear_book,
        remove_team,
    )
    daily = x.groupby([x.hour.dt.date, "size"]).pnl.sum().unstack()
    summary = x.groupby("size")[["pnl", "feedback_pnl", "filled"]].sum()
    summary["worst_day"] = daily.min()
    summary["eur_per_filled_mwh"] = summary.pnl / summary.filled
    print(summary.round(2).to_string())
    print("Worst days", daily.idxmin().to_dict())
