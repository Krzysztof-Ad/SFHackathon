"""Compare pinned V4 against the same policy with one extra planned-outage feature."""

import argparse
from datetime import date, timedelta
from pathlib import Path
import time

import pandas as pd

from replay_physical_spread import with_live
from replay_planned_outages import CAPS, HOUR, extension_features
from sfhackathon import connect
from sfhackathon.strategy_outages import fit_outage_spread, selective_outage_orders
from sfhackathon.strategy_scenarios import read_v4


def live_notices(end):
    """Read organizer notice versions for 2025 through the exclusive delivery date."""
    start = date(2025, 1, 1)
    rows = []
    with connect(timeout=4, max_retries=1) as client:
        status = client.get_game_status()
        if end > status["current_round"]["delivery_day"]:
            raise ValueError("Select a delivery cutoff at or before the current delivery day")
        while start < end:
            stop = min(start + timedelta(days=3), end)
            page = client.get_outage_notices(delivery_from=start, delivery_to=stop)
            if str(page["game_id"]) != str(status["game"]["id"]):
                raise ValueError("Notice response came from a different simulation")
            rows.extend(page["rows"])
            start = stop
            time.sleep(0.35)
    return pd.DataFrame(rows)


def replay_fold(v4, history, extra, start, stop):
    """Fit before the first gate, refit only the spread heads with expected offline MW, and compare."""
    released = history.dropna(subset=[v4.CLEAR, v4.SETTLE])
    train = released.loc[released.index + HOUR <= start - 12 * HOUR]
    future = released.loc[(released.index >= start) & (released.index < stop)]
    if future.empty:
        raise ValueError(f"No released products in {start} to {stop}")
    model = v4.fit_settlement(train)
    da, baseline, utilization = v4.predict_components(model, future, history_context=history)
    outage_model = fit_outage_spread(v4, model, train, extra)
    _, spread_features = v4.build_feature_matrices(future, history_context=history)
    extended = outage_model.predict(spread_features, extra)
    brief = {"products": future.index, "order_constraints": CAPS}
    books = {
        "V4": v4.build_bayesian_orders(brief, da, baseline, utilization),
        "V4 plus outages": v4.build_bayesian_orders(brief, da, extended, utilization),
        "Only affected hours": selective_outage_orders(v4, brief, da, baseline, extended, extra, utilization),
    }
    cash = {}
    for name, orders in books.items():
        for shift in (0, 5, 15):
            pnl = pd.Series(0.0, index=future.index)
            for side, direction in (("buy", 1), ("sell", -1)):
                entry = future[v4.CLEAR] + direction * shift
                eligible = [order for order in orders if order.side == side]
                filled, _ = v4._replay_fills(eligible, entry)
                pnl += filled * (future[v4.SETTLE] - entry)
            cash[name, shift] = pnl
    return pd.DataFrame(cash)


def main():
    """Score two archived half-year folds and optionally a fixed released simulation window."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--v4-source", type=Path, required=True)
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--live-end", type=date.fromisoformat, help="Exclusive 2025 date. Reads the official notice feed.")
    args = parser.parse_args()
    if bool(args.ledger) != bool(args.live_end):
        parser.error("Supply both --ledger and --live-end for a live-data replay")
    v4 = read_v4(args.v4_source)
    commodities = v4.load_commodities(args.archive)
    history = v4.indexed(pd.read_parquet(args.archive / "prices_hourly"))
    history = v4.attach_revisions(v4.attach_commodities(history, commodities), v4.load_revisions(args.archive))
    notices = pd.read_parquet(args.archive / "thermal_notices")
    historical_runs = [("2024-01-01", "2024-07-01"), ("2024-07-01", "2025-01-01")]
    runs = [(history, notices, historical_runs)]
    if args.ledger:
        live = with_live(history, commodities, args.ledger, v4)
        live_versions = pd.concat([notices, live_notices(args.live_end)]).drop_duplicates(["event_id", "version"])
        runs.append((live, live_versions, [("2025-01-01", args.live_end.isoformat())]))
    for context, versions, windows in runs:
        for column in ("published_utc", "start_utc", "end_utc"):
            versions[column] = pd.to_datetime(versions[column], utc=True)
        context = context.assign(delivery_day=context.index.normalize(), gate_utc=context.index.normalize() - 12 * HOUR)
        extra = extension_features(versions, context).survival
        for first, last in windows:
            start, stop = pd.to_datetime([first, last], utc=True)
            cash = replay_fold(v4, context, extra, start, stop)
            print(f"\n{start.date()} to {stop.date()} exclusive, {len(cash)} released hours")
            print(cash.sum().unstack().round())
            print("Worst daily EUR", cash.resample("D").sum().min().unstack().round(), sep="\n")
            if start.year == 2025:
                print("From February 20", cash.loc["2025-02-20":].sum().unstack().round(), sep="\n")
                daily = (cash["Only affected hours"] - cash["V4"]).resample("D").sum()
                weeks = daily.groupby((daily.index - start).days // 7).sum()
                summary = pd.DataFrame({"positive_blocks": (weeks > 0).sum(), "blocks": len(weeks),
                                        "best_block": weeks.max(), "worst_block": weeks.min(),
                                        "total_without_best": weeks.sum() - weeks.max()})
                print("Increment over V4 across consecutive seven-day blocks", summary.round(), sep="\n")


if __name__ == "__main__":
    main()
