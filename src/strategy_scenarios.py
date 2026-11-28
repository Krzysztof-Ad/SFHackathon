"""Replay a gate-conditioned joint auction and spread policy against a supplied V4 source file."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

import numpy as np
import pandas as pd

PRICE_FLOOR = -500.0
PRICE_CAP = 1200.0
HOUR = pd.Timedelta(hours=1)
STRESSES = (0.0, 5.0, 15.0)


def read_v4(source: Path):
    """Load a pinned V4 strategy module from disk for an offline comparison."""
    module_name = "scenario_replay_v4"
    spec = spec_from_file_location(module_name, source)
    module = module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def gate_fundamentals(history: pd.DataFrame) -> pd.DataFrame:
    """Use only gate provider forecasts and announced capacity to compute two MW features."""
    forecasts = {
        source: history.filter(regex=rf"^{source}_forecaster_\d+$").mean(axis=1)
        for source in ("load", "wind", "solar")
    }
    residual = forecasts["load"] - forecasts["wind"] - forecasts["solar"]
    return pd.DataFrame({"residual": residual, "margin": history["thermal_announced_mw"] - residual})


def limits(clearing: np.ndarray, spread: np.ndarray, stress: float) -> tuple[float, float]:
    """Choose a strictly ordered bid and ask that maximize expected stressed cash at 1 MW each."""
    buy_trigger = clearing + stress
    sell_trigger = clearing - stress
    grid = np.unique(np.clip(np.r_[
        PRICE_FLOOR, PRICE_CAP,
        (np.floor(buy_trigger * 100) + 1) / 100,
        (np.ceil(sell_trigger * 100) - 1) / 100,
    ], PRICE_FLOOR, PRICE_CAP))
    clipped_spread = np.clip(spread, -120, 120)
    buy = ((grid[:, None] > buy_trigger) * (clipped_spread - stress)).mean(axis=1)
    sell = ((grid[:, None] < sell_trigger) * (-clipped_spread - stress)).mean(axis=1)
    best_buy_through = np.maximum.accumulate(np.maximum(buy, 0.0))
    best_sell_from = np.maximum.accumulate(np.maximum(sell[::-1], 0.0))[::-1]
    paired_cash = best_buy_through[:-1] + best_sell_from[1:]
    split = int(np.argmax(paired_cash)) + 1
    if buy[-1] > paired_cash[split - 1] and buy[-1] >= sell[0]:
        return grid[-1], np.nan
    if sell[0] > paired_cash[split - 1]:
        return np.nan, grid[0]
    buy_i = int(np.argmax(buy[:split]))
    sell_i = int(np.argmax(sell[split:])) + split
    return (grid[buy_i] if buy[buy_i] > 0 else np.nan,
            grid[sell_i] if sell[sell_i] > 0 else np.nan)


def scenario_quotes(history, targets, clear_column, settle_column, neighbors, lookback_days, centers=None):
    """Quote using released same-hour observations or their paired walk-forward model residuals."""
    features = gate_fundamentals(history)
    outcomes = pd.DataFrame({"clearing": history[clear_column], "spread": history[settle_column] - history[clear_column]})
    if centers is None:
        target_centers = np.zeros((len(targets), 2))
    else:
        outcomes = outcomes - centers
        target_centers = centers.reindex(targets).to_numpy()
    pool = features.join(outcomes).dropna()
    quotes = np.full((len(targets), 2, 2), np.nan)
    loc = features.reindex(targets).to_numpy()
    for hour in range(24):
        same_hour = pool.loc[pool.index.hour == hour]
        physical = same_hour[["residual", "margin"]].to_numpy()
        clearing = same_hour["clearing"].to_numpy()
        spread = same_hour["spread"].to_numpy()
        releases = same_hour.index + HOUR
        for row in np.flatnonzero(targets.hour == hour):
            point = loc[row]
            if not np.isfinite(point).all():
                continue
            gate = targets[row].normalize() - 12 * HOUR
            start = releases.searchsorted(gate - pd.Timedelta(days=lookback_days))
            stop = releases.searchsorted(gate, side="right")
            count = min(neighbors, stop - start)
            if count < 20:
                continue
            distances = np.square(physical[start:stop] - point).sum(axis=1)
            selected = start + np.argpartition(distances, count - 1)[:count]
            clear_center, spread_center = target_centers[row]
            for i, stress in enumerate((0.0, 5.0)):
                quotes[row, i] = limits(clearing[selected] + clear_center, spread[selected] + spread_center, stress)
    return quotes


def v4_predictions(v4, history, start, end):
    """Fit V4 before the first delivery gate and predict each product in one later fold."""
    future = history.loc[(history.index >= start) & (history.index < end)]
    gate = pd.Timestamp(start, tz="UTC") - 12 * HOUR
    model = v4.fit_settlement(history.loc[history.index + HOUR <= gate])
    clearing, spread, util = v4.predict_components(model, future, history_context=history)
    return pd.DataFrame({"clearing": clearing, "spread": spread}, index=future.index), util


def v4_quotes(v4, predictions, util):
    """Build V4's one-row-per-side quotes at the shared 1 MW size."""
    caps = dict(price_floor_eur_mwh=PRICE_FLOOR, price_cap_eur_mwh=PRICE_CAP,
                max_orders_per_side_per_product=1, max_buy_mw_per_product=1.0, max_sell_mw_per_product=1.0)
    brief = {"order_constraints": caps, "products": predictions.index}
    orders = v4.build_bayesian_orders(brief, predictions["clearing"], predictions["spread"], util)
    by_side = {(order.delivery_utc, order.side): order.price_eur_mwh for order in orders}
    return np.array([[by_side.get((hour, side), np.nan) for side in ("buy", "sell")] for hour in predictions.index])


def report(name, quotes, clearing, spread):
    """Print EUR and fill counts for historical entry and two adverse entry shifts."""
    bid, ask = quotes.T
    for shift in STRESSES:
        buy = bid > clearing + shift
        sell = ask < clearing - shift
        cash = buy * (spread - shift) + sell * (-spread - shift)
        print(f"  {name:21} shift {shift:2.0f}  EUR {cash.sum():10,.0f}  MWh {buy.sum() + sell.sum():6,d}", flush=True)


def main():
    """Run two 2024 gate-aligned folds without connecting to the competition API."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Directory containing the verified historical parquet datasets")
    parser.add_argument("--v4-source", type=Path, required=True, help="Pinned V4 strategy.py to benchmark")
    parser.add_argument("--neighbors", type=int, default=60)
    parser.add_argument("--lookback-days", type=int, default=365)
    args = parser.parse_args()
    if args.neighbors < 20 or args.lookback_days < 20:
        parser.error("Require at least 20 candidate observations and 20 lookback days")
    v4 = read_v4(args.v4_source)
    history = v4.indexed(pd.read_parquet(args.archive / "prices_hourly"))
    labels = history.dropna(subset=[v4.CLEAR, v4.SETTLE])
    dates = ("2023-07-01", "2024-01-01", "2024-07-01", "2025-01-01")
    full = v4.attach_revisions(v4.attach_commodities(labels, v4.load_commodities(args.archive)), v4.load_revisions(args.archive))
    print("Fitting three chronological V4 folds, including 2023 H2 for paired residuals", flush=True)
    folds = [v4_predictions(v4, full, start, end) for start, end in zip(dates, dates[1:])]
    centers = pd.concat([predictions for predictions, _ in folds])
    for (start, end), (predictions, util) in zip(zip(dates[1:], dates[2:]), folds[1:]):
        future = labels.loc[predictions.index]
        clearing = future[v4.CLEAR].to_numpy()
        spread = future[v4.SETTLE].to_numpy() - clearing
        print(f"\n{start} to {end} exclusive  {len(future):,} products", flush=True)
        quotes = scenario_quotes(history, future.index, v4.CLEAR, v4.SETTLE, args.neighbors, args.lookback_days)
        adjusted = scenario_quotes(history, future.index, v4.CLEAR, v4.SETTLE,
                                   args.neighbors, args.lookback_days, centers=centers)
        report("V4", v4_quotes(v4, predictions, util), clearing, spread)
        report("Scenarios", quotes[:, 0], clearing, spread)
        report("Scenarios, €5 guard", quotes[:, 1], clearing, spread)
        report("Recentered", adjusted[:, 0], clearing, spread)
        report("Recentered, €5 guard", adjusted[:, 1], clearing, spread)


if __name__ == "__main__":
    main()
