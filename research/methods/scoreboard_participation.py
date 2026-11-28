"""Compare paper and actual cash on the same noon-to-noon scoreboard releases."""

import argparse
from pathlib import Path

import pandas as pd


def matched_releases(standings, paper, cutoff, policies, excluded_days):
    """Pair complete 60 MW releases with the fifth-place mark and reconciled V3 P&L."""
    snapshots = standings.copy()
    snapshots["cutoff"] = pd.to_datetime(snapshots.cutoff, utc=True)
    snapshots = snapshots.drop_duplicates("cutoff").set_index("cutoff").sort_index()
    deltas = snapshots[["fifth", "pnl"]].diff()
    daily = snapshots.index.to_series().diff().eq(pd.Timedelta(days=1))
    prices = paper.loc[paper.cap.eq(60) & paper.model.isin(policies)].copy()
    prices["time"] = pd.to_datetime(prices.time, utc=True)
    prices = prices.loc[~prices.time.dt.date.isin(excluded_days)]
    hourly = prices.pivot(index="time", columns="model", values="pnl").reindex(
        columns=policies
    )
    rows = []
    for end, delta in deltas.loc[daily & (deltas.index <= cutoff)].iterrows():
        hours = pd.date_range(
            end - pd.Timedelta(days=1), end, freq="h", inclusive="left"
        )
        book = hourly.reindex(hours)
        if book.isna().any().any():
            continue
        sums = book.sum()
        if abs(sums["v3_native"] - delta.pnl) > 1:
            raise ValueError(
                f"Official and paper V3 differ by more than one euro at {end}"
            )
        rows.append({"cutoff": end, "fifth": delta.fifth, **sums.to_dict()})
    if not rows:
        raise ValueError("No complete matched releases")
    return pd.DataFrame(rows).set_index("cutoff")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "standings", type=Path, help="Timestamped phase-ranks JSON lines"
    )
    parser.add_argument(
        "paper", type=Path, help="Hourly thermal_gate/v5_score.py Parquet"
    )
    parser.add_argument("cutoff", type=lambda x: pd.Timestamp(x, tz="UTC"))
    parser.add_argument(
        "--exclude-day",
        action="append",
        default=[],
        type=lambda x: pd.Timestamp(x).date(),
        help="Simulated delivery date when a different book actually traded",
    )
    args = parser.parse_args()
    policies = [
        "v3_native",
        "v3_tight",
        "v5_no_trail_native",
        "v5_no_trail_native_cap5",
    ]
    matched = matched_releases(
        pd.read_json(args.standings, lines=True),
        pd.read_parquet(args.paper),
        args.cutoff,
        policies,
        args.exclude_day,
    )
    for direction, group in (
        ("rising", matched[matched.fifth > 0]),
        ("falling", matched[matched.fifth < 0]),
    ):
        print(direction, len(group), "releases; mean EUR")
        print(group.mean().round().to_string())
