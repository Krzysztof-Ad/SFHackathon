"""Insert frozen V3 paper books into released curves after removing our actual orders."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from paper_v3_allocation import released_captures
from replay_v3_allocation import LEDGER, read_live, summary
from replay_v3_allocation_curves import (
    CURVES,
    EMPTY,
    clear_many,
    normalize_prices,
    remove_incumbent,
)


def scaled_steps(prices, supply, demand, cap):
    """Scale exact 20 MW interior steps to the new cap as a rival-order proxy."""
    supply_steps = np.diff(supply, prepend=0.0)
    demand_steps = -np.diff(demand, append=0.0)
    interior = (prices > -500.0) & (prices < 1200.0)
    buy = interior & (np.abs(demand_steps - 20.0) <= 0.00101)
    sell = interior & (np.abs(supply_steps - 20.0) <= 0.00101)
    supply += (cap - 20.0) * np.cumsum(sell)
    demand += (cap - 20.0) * np.cumsum(buy[::-1])[::-1]
    return int(buy.sum()), int(sell.sum())


def paper_inputs(directory, frame):
    """Return frozen book slices only for fully settled, matching predeadline rounds."""
    hours = {}
    for _, item, target in released_captures(directory, frame):
        books = {
            int(cap): {name: np.asarray(book) for name, book in candidates.items()}
            for cap, candidates in item.get("books", {}).items()
        }
        for i, stamp in enumerate(target.index):
            hours[stamp] = (i, books)
    return hours


def score(ledger, papers, curve_files):
    """Reclear frozen wide books with observed and mechanically scaled rival steps."""
    frame, raw = read_live(ledger)
    return reclear(frame, raw, paper_inputs(papers, frame), curve_files)


def reclear(frame, raw, plan, curve_files, shocks=(0, 5)):
    """Score a prepared plan by inserting its quote arrays into matched live auctions."""
    own = raw[raw.complete].copy()
    own["position"] = own.filled * own.side.map({"buy": 1, "sell": -1})
    official = own.groupby("time")[["cash", "filled", "position"]].sum()
    matched = set()
    rows = []
    for path in curve_files:
        data = pd.read_parquet(path)
        for stamp, hour in data[data.delivery_utc.isin(plan)].groupby("delivery_utc", sort=False):
            if stamp in matched:
                continue
            actual = frame.loc[stamp]
            prices, supply, demand = normalize_prices(*hour[CURVES].to_numpy().T)
            clearing, _, _ = clear_many(prices, supply, demand, EMPTY, EMPTY, EMPTY, EMPTY)
            if abs(clearing - actual.clearing) > 0.001:
                continue
            if actual.v3_buy not in prices or actual.v3_sell not in prices:
                continue
            prices, supply, demand = remove_incumbent(
                prices, supply, demand, actual.v3_buy, actual.v3_sell
            )
            matched.add(stamp)
            settlement = actual.clearing + actual.spread
            p, buy, sell = clear_many(
                prices,
                supply,
                demand,
                np.array([actual.v3_buy]),
                np.array([20.0]),
                np.array([actual.v3_sell]),
                np.array([20.0]),
            )
            cash, filled, actual_net = official.loc[stamp, ["cash", "filled", "position"]]
            rows.append(
                (stamp, 20, "official", "observed", 0, cash, filled, 0, 0, actual_net, actual_net)
            )
            rows.append(
                (
                    stamp,
                    20,
                    "reinsertion",
                    "observed",
                    0,
                    (buy - sell) * (settlement - p),
                    buy + sell,
                    0,
                    0,
                    buy - sell,
                    actual_net,
                )
            )
            i, books = plan[stamp]
            for cap, book in books.items():
                scaled_supply, scaled_demand = supply.copy(), demand.copy()
                num_buy, num_sell = scaled_steps(prices, scaled_supply, scaled_demand, cap)
                for scenario, s, d, nb, ns in (
                    ("observed", supply, demand, 0, 0),
                    ("scaled", scaled_supply, scaled_demand, num_buy, num_sell),
                ):
                    for name, ladder in book.items():
                        bids, asks, buy_mw, *sell_mw = ladder
                        sell_mw = sell_mw[0] if sell_mw else buy_mw
                        for shock in shocks:
                            bid = (bids[i] - shock).clip(-500, 1200).round(4)
                            ask = (asks[i] + shock).clip(-500, 1200).round(4)
                            p, buy, sell = clear_many(prices, s, d, bid, buy_mw[i], ask, sell_mw[i])
                            cash = (buy - sell) * (settlement - p) - (buy + sell) * shock
                            rows.append(
                                (
                                    stamp,
                                    cap,
                                    name,
                                    scenario,
                                    shock,
                                    cash,
                                    buy + sell,
                                    nb,
                                    ns,
                                    buy - sell,
                                    actual_net,
                                )
                            )
    if not matched:
        raise ValueError("No candidate books match the supplied live curves")
    results = pd.DataFrame(
        rows,
        columns=[
            "time",
            "cap",
            "model",
            "scenario",
            "shock",
            "pnl",
            "mwh",
            "rival_buy",
            "rival_sell",
            "position",
            "actual_position",
        ],
    )
    print(f"Matched {len(matched)} of {len(plan)} released candidate hours")
    return results


def report(results):
    """Print paired EUR, worst day and drawdown by cap and rival scenario."""
    dates = results.time.dt.normalize()
    complete = dates[results.model == "official"].value_counts()
    complete = complete[complete == 24].index
    results = results[dates.isin(complete)].sort_values("time")
    rows = []
    for (cap, model, scenario, shock), group in results.groupby(["cap", "model", "scenario", "shock"]):
        date = pd.DatetimeIndex(group.time)
        pnl = group.pnl.to_numpy()
        days, cash, _, worst, drawdown, mwh, wins, _, _ = summary(date, pnl, group.mwh.to_numpy(), pnl)
        rows.append(
            (
                cap,
                model,
                scenario,
                shock,
                days,
                cash,
                worst,
                drawdown,
                mwh,
                wins,
                group.rival_buy.sum(),
                group.rival_sell.sum(),
            )
        )
    print(
        pd.DataFrame(
            rows,
            columns=[
                "cap",
                "model",
                "scenario",
                "shock",
                "days",
                "pnl",
                "worst",
                "drawdown",
                "mwh",
                "wins",
                "rival_buy_steps",
                "rival_sell_steps",
            ],
        )
        .round(2)
        .to_string(index=False)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=LEDGER)
    parser.add_argument("--papers", type=Path, required=True)
    parser.add_argument("--curves", type=Path, nargs="+", required=True)
    parser.add_argument(
        "--output", type=Path, help="Write paired hourly cash and fill results to Parquet"
    )
    args = parser.parse_args()
    results = score(args.ledger, args.papers, args.curves)
    if args.output:
        results.to_parquet(args.output, index=False)
    report(results)


if __name__ == "__main__":
    main()
