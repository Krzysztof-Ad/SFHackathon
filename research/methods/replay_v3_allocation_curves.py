"""Reclear V3 auction allocation policies against historical or cached live curves."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from replay_v3_allocation import (
    ARCHIVE_PERIODS,
    input_options,
    policies,
    read_history,
    read_live,
    summary,
)
from v3_allocation_ladders import live_outlook, plan

CURVES = ["price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"]
EMPTY = np.array([], dtype=float)


def clear_many(prices, supply, demand, bl, bv, sl, sv):
    """Return clearing EUR/MWh and total team buy and sell fills in MW, historical-first at a tie."""
    buy_active = bv > 0
    sell_active = sv > 0
    bl, bv = bl[buy_active], bv[buy_active]
    sl, sv = sl[sell_active], sv[sell_active]
    grid = np.union1d(prices, np.r_[bl, sl])
    hs = np.r_[0.0, supply][np.searchsorted(prices, grid, side="right")]
    hd = np.r_[demand, 0.0][np.searchsorted(prices, grid, side="left")]
    added_s = (grid[:, None] >= sl) @ sv
    added_d = (grid[:, None] <= bl) @ bv
    supply_total = hs + added_s
    demand_total = hd + added_d
    i = int(np.argmax(supply_total >= np.r_[demand_total[1:], 0.0]))
    price = grid[i]
    volume = min(supply_total[i], demand_total[i])
    # At every strictly better rung all team volume there fills. On the clearing rung the
    # remaining volume uses historical-first priority, consistent with the single-row engine.
    buy = float(
        bv[bl > price].sum() + np.clip(volume - hd[i] - bv[bl > price].sum(), 0.0, bv[bl == price].sum())
    )
    sell = float(
        sv[sl < price].sum() + np.clip(volume - hs[i] - sv[sl < price].sum(), 0.0, sv[sl == price].sum())
    )
    return price, buy, sell


def normalize_prices(prices, supply, demand):
    """Keep inclusive demand and supply when API rounding creates equal price levels."""
    order = np.argsort(prices, kind="stable")
    prices, supply, demand = prices[order], supply[order], demand[order]
    unique, first, count = np.unique(prices, return_index=True, return_counts=True)
    return unique, supply[first + count - 1], demand[first]


def remove_incumbent(prices, supply, demand, buy, sell):
    """Remove 20 MW at each actual V3 limit and drop now-empty price levels."""
    supply = supply - 20 * (prices >= sell)
    demand = demand - 20 * (prices <= buy)
    supply_step = np.diff(supply, prepend=0)
    demand_step = -np.diff(demand, append=0)
    if min(supply_step.min(), demand_step.min()) < -0.002:
        raise ValueError("Incumbent subtraction violates curve monotonicity")
    keep = (supply_step > 0.0005) | (demand_step > 0.0005)
    return prices[keep], supply[keep], demand[keep]


def replay(frame, outlook, curve_files, official=None):
    """Return matched hourly counterfactual cash with fixed released settlement."""
    base = policies(frame, 28)
    fast = policies(frame, 14)
    ladders = {cap: plan(frame, cap, outlook) for cap in (60, 180)}
    valid = frame[frame.spread.notna()]
    index = {ts: i for i, ts in enumerate(frame.index)}
    records = []
    matched = set()
    if official is not None:
        official = official[official.complete].copy()
        official["position"] = official.filled * official.side.map({"buy": 1, "sell": -1})
        official = official.groupby("time")[["cash", "filled", "position"]].sum()
    for path in curve_files:
        curves = pd.read_parquet(path)
        for stamp, hour in curves[curves.delivery_utc.isin(valid.index)].groupby(
            "delivery_utc", sort=False
        ):
            if stamp in matched:
                continue
            i = index[stamp]
            q = frame.iloc[i]
            prices, supply, demand = hour[CURVES].to_numpy().T
            if official is not None:
                prices, supply, demand = normalize_prices(prices, supply, demand)
            clearing, _, _ = clear_many(prices, supply, demand, EMPTY, EMPTY, EMPTY, EMPTY)
            tolerance = 0.001 if official is not None else 1e-7
            if abs(clearing - q.clearing) > tolerance:
                if official is not None:
                    continue
                raise ValueError(f"Historical price grid mismatch at {stamp}")
            if official is not None:
                if stamp not in official.index:
                    continue
                prices, supply, demand = remove_incumbent(prices, supply, demand, q.v3_buy, q.v3_sell)
                actual = official.loc[stamp]
                records.append((stamp, "official", 0, actual.cash, actual.filled, actual.position))
            matched.add(stamp)
            settlement = q.clearing + q.spread
            for stress in (0, 5):
                for name, orders in (
                    ("V3_20", base["V3_20"]),
                    ("sizing28", base["sizing20"]),
                    ("conditional14", fast["conditional20"]),
                    ("mean14", fast["mean20"]),
                ):
                    bid, ask, buy, sell = orders[i]
                    price, filled_buy, filled_sell = clear_many(
                        prices,
                        supply,
                        demand,
                        np.array([max(-500.0, bid - stress)]),
                        np.array([buy]),
                        np.array([min(1200.0, ask + stress)]),
                        np.array([sell]),
                    )
                    mwh = filled_buy + filled_sell
                    cash = (filled_buy - filled_sell) * (settlement - price) - mwh * stress
                    records.append((stamp, name, stress, cash, mwh, filled_buy - filled_sell))
                for cap, books in ladders.items():
                    for name, (bids, asks, volumes) in books.items():
                        bl = (bids[i] - stress).clip(-500, 1200).round(4)
                        sl = (asks[i] + stress).clip(-500, 1200).round(4)
                        price, buy, sell = clear_many(
                            prices, supply, demand, bl, volumes[i], sl, volumes[i]
                        )
                        mwh = buy + sell
                        cash = (buy - sell) * (settlement - price) - mwh * stress
                        records.append((stamp, f"{name}{cap}", stress, cash, mwh, buy - sell))
    if not records:
        raise ValueError("No released hours matched the supplied curves")
    return pd.DataFrame(records, columns=["time", "policy", "stress", "pnl", "mwh", "position"])


def report(results, periods):
    """Print matched curve execution totals and downside by UTC period."""
    for start, end in periods:
        hourly = results[(results.time >= start) & (results.time < end)].sort_values("time")
        rows = []
        for (name, stress), group in hourly.groupby(["policy", "stress"]):
            _, pnl, _, worst, drawdown, mwh, winning, _, _ = summary(
                pd.DatetimeIndex(group.time),
                group.pnl.to_numpy(),
                group.mwh.to_numpy(),
                group.pnl.to_numpy(),
            )
            rows.append((name, stress, len(group), pnl, worst, drawdown, mwh, winning))
        print(start, end, "exclusive")
        print(
            pd.DataFrame(
                rows,
                columns=["policy", "stress", "hours", "pnl", "worst", "drawdown", "mwh", "win_days"],
            )
            .round(2)
            .to_string(index=False)
        )


def settlement_stress(results, coefficients):
    """Charge an illustrative EUR/MWh penalty per MW of change from actual live exposure."""
    actual = results.loc[results.policy == "official"].set_index("time").position
    replayed = results.loc[results.policy != "official"].copy()
    change = (replayed.position - replayed.time.map(actual)).abs()
    for coefficient in coefficients:
        replayed[f"{coefficient:g}"] = replayed.pnl - coefficient * change * replayed.mwh
    columns = ["pnl", *[f"{value:g}" for value in coefficients]]
    print(replayed.groupby(["policy", "stress"])[columns].sum().round(2).to_string())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    input_options(parser)
    parser.add_argument("--archive", type=Path, help="Organizer archive directory")
    parser.add_argument("--live-curves", type=Path, nargs="+", help="Cached live curve parquet files")
    parser.add_argument("--output", type=Path, help="Write paired hourly curve results to Parquet")
    parser.add_argument(
        "--settlement-penalty",
        type=float,
        nargs="+",
        default=[],
        help="Adverse EUR/MWh per MW deviation from actual live position",
    )
    args = parser.parse_args()
    if args.settlement_penalty and not args.ledger:
        parser.error("--settlement-penalty requires --ledger")
    if args.ledger:
        if not args.live_curves:
            parser.error("--ledger requires one or more --live-curves files")
        quotes, official = read_live(args.ledger)
        outlook = live_outlook(args.ledger)
        curves = args.live_curves
        periods = [("2025-03-11", "2025-03-30")]
    else:
        if not args.archive:
            parser.error("--historical-quotes requires --archive")
        quotes = read_history(args.historical_quotes)
        official = None
        outlook = pd.read_parquet(args.archive / "prices_hourly").set_index("delivery_utc")
        curves = sorted((args.archive / "day_ahead_curves").glob("2024*.parquet"))
        periods = ARCHIVE_PERIODS
    results = replay(quotes, outlook, curves, official)
    if args.output:
        results.to_parquet(args.output, index=False)
    report(results, periods)
    if args.settlement_penalty:
        settlement_stress(results, args.settlement_penalty)


if __name__ == "__main__":
    main()
