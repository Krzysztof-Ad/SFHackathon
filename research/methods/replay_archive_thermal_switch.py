"""Replay pinned V3 and the trailed thermal switch on the organizer's zero-team 2024 curves."""

import argparse
import sys
from importlib import import_module
from pathlib import Path

import numpy as np
import pandas as pd
from replay_v3_allocation import read_history
from replay_v3_allocation_curves import CURVES, EMPTY, clear_many
from threadpoolctl import threadpool_limits

THRESHOLD = 17.515647888183594
VOLUME = np.array([20.0])
PERIODS = (("2024-01-01", "2024-07-01"), ("2024-07-01", "2025-01-01"))
HOUR = pd.Timedelta(hours=1)
DAY = pd.Timedelta(days=1)


def thermal_source(checkout, snapshots, archive):
    """Load checked-in thermal fit and predict code using explicit local resources."""
    package = checkout.resolve() / "research/methods/thermal_gate"
    if not (package / "candidate.py").is_file() or not (archive / "manifest.json").is_file():
        raise ValueError("Supply a thermal research checkout and extracted organizer archive")
    sys.path.insert(0, str(package))
    frozen = import_module("frozen")
    frozen.MODELS = snapshots.resolve()
    # candidate.py discovers its archive at import. Use the supplied archive's parent
    # instead of requiring an organizer archive under the caller's home directory.
    frozen.pinned_strategy("v4").CACHE = archive.resolve().parent
    candidate = import_module("candidate")
    candidate.ARCHIVE = archive.resolve()
    return candidate


def thermal_quotes(candidate, history, prompts, start, end):
    """Fit the thermal model before the half-year opening gate and price its 24-hour books."""
    cut = pd.Timestamp(start, tz="UTC") - 12 * HOUR
    targets = [candidate.v.CLEAR, candidate.v.SETTLE]
    train = history[history.index < cut].dropna(subset=targets)
    model = candidate.fit_prices(train, prompts)
    quotes = []
    for day in pd.date_range(start, end, inclusive="left", tz="UTC"):
        hours = history.index[(history.index >= day) & (history.index < day + DAY)]
        if len(hours) == 24:
            quotes.append(candidate.predict(history, prompts, hours, model))
    return pd.concat(quotes)


def reclear(archive, books):
    """Return matched 20 MW cash and fills for the V3, thermal, midpoint and switched books."""
    months = set(books.index.strftime("%Y-%m"))
    rows = []
    for path in sorted((archive / "day_ahead_curves").glob("*.parquet")):
        if path.stem not in months:
            continue
        frame = pd.read_parquet(path)
        for stamp, hour in frame[frame.delivery_utc.isin(books.index)].groupby("delivery_utc"):
            limits = books.loc[stamp]
            grid = hour[CURVES].to_numpy().T
            reference, _, _ = clear_many(*grid, EMPTY, EMPTY, EMPTY, EMPTY)
            if abs(reference - limits.clearing) >= 0.002:
                raise ValueError(f"Historical curve and cleared DA differ at {stamp}")
            settlement = limits.clearing + limits.spread
            use_thermal = abs(limits.trail) > THRESHOLD
            pairs = {
                "v3": (limits.v3_buy, limits.v3_sell),
                "thermal": (limits.buy_limit, limits.sell_limit),
                "midpoint": (
                    (limits.v3_buy + limits.buy_limit) / 2,
                    (limits.v3_sell + limits.sell_limit) / 2,
                ),
            }
            for name, (bid, ask) in pairs.items():
                price, buy, sell = clear_many(
                    *grid,
                    np.array([round(bid, 4)]),
                    VOLUME,
                    np.array([round(ask, 4)]),
                    VOLUME,
                )
                cash, mwh = (buy - sell) * (settlement - price), buy + sell
                rows.append((stamp, name, cash, mwh, use_thermal))
                if name == ("thermal" if use_thermal else "v3"):
                    rows.append((stamp, "switch", cash, mwh, use_thermal))
    results = pd.DataFrame(rows, columns=["hour", "book", "cash", "mwh", "use_thermal"])
    if results.hour.nunique() != len(books):
        raise ValueError(f"Missing historical curve hours ({results.hour.nunique()} / {len(books)})")
    days = results[results.book.eq("v3")].hour.dt.normalize().value_counts()
    return results[results.hour.dt.normalize().isin(days[days.eq(24)].index)]


def summarize(results):
    """Compute gross and fixed-fill adverse EUR and the worst complete delivery day."""
    values = results.assign(stress5=results.cash - 5 * results.mwh)
    report = values.groupby("book")[["cash", "stress5"]].sum()
    daily = values.groupby(["book", values.hour.dt.normalize()]).cash.sum()
    report["worst_day"] = daily.groupby(level="book").min()
    return report.reindex(["v3", "thermal", "midpoint", "switch"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True, help="Extracted organizer archive")
    parser.add_argument(
        "--thermal-checkout", type=Path, required=True, help="Thermal research Git checkout"
    )
    parser.add_argument(
        "--fit-snapshots", type=Path, required=True, help="Frozen thermal training Parquets"
    )
    parser.add_argument(
        "--v3-hourly", type=Path, required=True, help="2024 CSV from replay_model_combination.py"
    )
    parser.add_argument("--hourly", type=Path, help="Optional replay output in Parquet format")
    args = parser.parse_args()

    candidate = thermal_source(args.thermal_checkout, args.fit_snapshots, args.archive)
    history, prompts = candidate.frozen_training("da")
    incumbent = read_history(args.v3_hourly)[["v3_buy", "v3_sell", "clearing", "spread"]]
    outputs = []
    with threadpool_limits(limits=1):
        for start, end in PERIODS:
            thermal = thermal_quotes(candidate, history, prompts, start, end)
            books = (
                thermal[["buy_limit", "sell_limit", "trail"]]
                .join(incumbent, how="inner", validate="one_to_one")
                .dropna()
            )
            results = reclear(args.archive, books)
            switch = results[results.book.eq("switch")]
            print(
                f"{start} to {end} exclusive, {len(switch)} hours, {switch.use_thermal.sum()} switched"
            )
            print(summarize(results).round(2).to_string(), flush=True)
            outputs.append(results)
    if args.hourly:
        pd.concat(outputs, ignore_index=True).to_parquet(args.hourly, index=False)


if __name__ == "__main__":
    main()
