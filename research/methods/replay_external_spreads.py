"""Fetch and replay the frozen Slovak native-quarter holdout, caching raw OKTE JSON responses."""

import argparse
import calendar
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
import pandas as pd

from replay_adaptive_strategies import block_interval, neutral_pairs
from replay_spread_attribution import hour_pairs, within_hour


WARMUP = "2025-10-01"
START = "2026-01-01"
END = "2026-10-31"


def download(cache, route, start, end, **parameters):
    """Return cached OKTE bytes for inclusive date bounds, logging each response hash."""
    query = urlencode(dict(deliveryDayFrom=start, deliveryDayTo=end, **parameters))
    file = cache / f"{route.replace('/', '-')}-{start}-{end}"
    if not file.exists():
        with urlopen(f"https://isot.okte.sk/api/v1/{route}?{query}", timeout=45) as response:
            payload = response.read()
        file.write_bytes(payload)
    payload = file.read_bytes()
    print(f"{file.name} {len(payload)} {hashlib.sha256(payload).hexdigest()}\n", end="")
    return payload


def load_prices(cache, end=END):
    """Read OKTE final DAM and native IDM weighted prices into Bratislava day-by-quarter panels."""
    def load_range(job):
        route, first, last = job
        parameters = {"productType": 15} if route == "idm/results" else {}
        return pd.DataFrame(json.loads(download(cache, route, str(first.date()),
                                                str(last.date()), **parameters)))

    days = pd.date_range(WARMUP, end, name="day")
    auction_jobs = [("dam/results", month,
                     min(month.replace(day=calendar.monthrange(month.year, month.month)[1]), days[-1]))
                    for month in pd.date_range(WARMUP, end, freq="MS")]
    intraday_jobs = [("idm/results", day, min(day + pd.Timedelta(days=4), days[-1]))
                     for day in days[::5]]
    with ThreadPoolExecutor(max_workers=8) as workers:
        frames = list(workers.map(load_range, auction_jobs + intraday_jobs))
    da_frames = [frame.loc[frame.publicationStatus.eq("final"), ["deliveryDay", "period", "price"]]
                 for frame in frames[:len(auction_jobs)]]
    id_frames = [frame[["deliveryDay", "period", "priceWeightedAverage"]].rename(
                    columns={"priceWeightedAverage": "price"})
                 for frame in frames[len(auction_jobs):]]

    panels = []
    for frames in (da_frames, id_frames):
        prices = pd.concat(frames, ignore_index=True).rename(columns={"deliveryDay": "day"})
        prices["day"] = pd.to_datetime(prices.day)
        ordinary = prices.groupby("day").period.nunique().eq(96)
        prices = prices[prices.day.isin(ordinary[ordinary].index)]
        panel = prices.pivot(index="day", columns="period", values="price")
        panels.append(panel.reindex(index=days, columns=range(1, 97)).apply(pd.to_numeric))
    return panels


def forecast(auction, intraday):
    """Build pre-gate €/MWh spread forecasts using settled history no newer than D−2."""
    complete = auction.notna().all(axis=1) & intraday.notna().all(axis=1)
    spread = (intraday - auction).where(complete, axis=0)
    past = spread.shift(2)
    trailing = past.rolling(28, min_periods=20)
    daily_level = past.mean(axis=1)
    premium = (daily_level.rolling(7, min_periods=4).median() / 2).clip(-5, 5)

    # Smooth level and shape independently so a common shock cannot dominate the slot forecast.
    residual = within_hour(spread)
    hour_average = past - residual.shift(2)
    hours = hour_average.sub(daily_level, axis=0).rolling(28, min_periods=20).median()
    observed_shape = residual.shift(2).rolling(28, min_periods=20).mean()
    da_residual = within_hour(auction)
    id_residual = within_hour(intraday).where(complete, axis=0)
    cross_product = (da_residual * id_residual).mean(axis=1).shift(2)
    da_squared = (da_residual ** 2).mean(axis=1).where(complete).shift(2)
    covariance = cross_product.rolling(28, min_periods=20).sum()
    variance = da_squared.rolling(28, min_periods=20).sum()
    beta = covariance.div(variance).where(variance.ne(0), 1).clip(0, 1)
    day_ahead_shape = da_residual.shift(2).rolling(28, min_periods=20).mean()
    quarter = (observed_shape + day_ahead_shape.mul(beta - 1, axis=0)) / 2
    return spread, {
        "hybrid": (hours + quarter).add(premium, axis=0),
        "mean": trailing.mean(),
        "median": trailing.median(),
        "last week": spread.shift(7),
        "negative DA shape": -day_ahead_shape,
    }


def capped_positions(signal, hurdle):
    """Return up to 24 ranked 1 MWh positions/day, with at most 16 on either side."""
    size = np.zeros_like(signal, dtype=int)
    for date, day in enumerate(signal):
        for index in np.argsort(-np.abs(day), kind="stable"):
            if abs(day[index]) <= hurdle:
                break
            side = int(np.sign(day[index]))
            if np.count_nonzero(size[date] == side) < 16:
                size[date, index] = side
            if np.count_nonzero(size[date]) == 24:
                break
    return size


def hour_positions(signal, hurdle):
    """Retain the strongest 12 eligible hour-neutral pairs, each of two 1 MWh orders."""
    hourly = signal.reshape(-1, 24, 4)
    positions = hour_pairs(hourly, hurdle)
    strength = np.where(np.abs(positions).sum(axis=2) > 0, np.ptp(hourly, axis=2), -np.inf)
    rank = np.argsort(np.argsort(-strength, axis=1, kind="stable"), axis=1)
    return (positions * (rank < 12)[..., None]).reshape(-1, 96)


def score(signals, realized, hurdle, cost):
    """Return daily net euros and traded MWh for each preregistered policy."""
    values = {key: value.to_numpy() for key, value in signals.items()}
    orders = {name: capped_positions(values[name], hurdle)
              for name in ("hybrid", "mean", "median", "last week")}
    orders["daily pairs"] = neutral_pairs(signals["mean"], hurdle).to_numpy()
    orders["hour pairs spread"] = hour_positions(values["mean"], hurdle)
    orders["hour pairs DA"] = hour_positions(values["negative DA shape"], hurdle)
    orders["no trade"] = np.zeros_like(orders["hybrid"])
    volume = {name: np.abs(position).sum(axis=1) for name, position in orders.items()}
    result = {name: (position * realized.to_numpy()).sum(axis=1) - cost * volume[name]
              for name, position in orders.items()}
    return pd.DataFrame(result, index=realized.index), pd.DataFrame(volume, index=realized.index)


def report(cash, volume):
    """Print policy totals, net EUR per MWh, drawdown and monthly net EUR."""
    cumulative = cash.cumsum()
    drawdown = (cumulative.cummax().clip(lower=0) - cumulative).max()
    print(pd.DataFrame({"euros": cash.sum(), "MWh": volume.sum(),
                        "EUR/MWh": cash.sum().div(volume.sum()),
                        "drawdown": drawdown, "worst day": cash.min()}).round(2).to_string())
    print(cash.groupby(cash.index.to_period("M")).sum().round(2).to_string())


def evaluate(auction, intraday, start=START, end=END):
    """Compare policies on their common Slovak holdout and print the frozen decision result."""
    spread, signals = forecast(auction, intraday)
    raw_matched = spread.notna().all(axis=1).loc[start:end]
    eligible = raw_matched.copy()
    for signal in signals.values():
        eligible &= signal.notna().all(axis=1).loc[start:end]
    ordinary = pd.Series(True, index=raw_matched.index)
    ordinary.loc[ordinary.index.intersection(pd.to_datetime(["2026-03-29", "2026-10-25"]))] = False
    coverage = pd.DataFrame({"ordinary": ordinary, "matched": raw_matched, "scored": eligible})
    print("Days by month:")
    monthly_coverage = coverage.groupby(coverage.index.to_period("M")).sum()
    print(monthly_coverage.to_string())
    if not eligible.any():
        print("No common eligible holdout dates. Decision bar cannot be evaluated.")
        return
    dates = eligible.index[eligible]
    selected = {key: signal.loc[dates] for key, signal in signals.items()}
    realized = spread.loc[dates]
    for hurdle, cost in ((2, 2), (2, 10), (10, 10)):
        print(f"\nEntry hurdle EUR {hurdle}, cost EUR {cost}/MWh:")
        cash, volume = score(selected, realized, hurdle, cost)
        report(cash, volume)
        if (hurdle, cost) == (2, 2):
            total = cash.sum()
            best = total.drop("hybrid").idxmax()
            difference = cash.hybrid - cash[best]
            empty = not any((difference.index[i + 6] - difference.index[i]).days == 6
                            for i in range(len(difference) - 6))
            lo, hi = (np.nan, np.nan) if empty else block_interval(difference)
            successes = (difference.groupby(difference.index.to_period("M")).sum() > 0).sum()
            coverage_passed = (eligible.sum() / ordinary.sum() >= 0.85 and
                               (monthly_coverage.scored / monthly_coverage.ordinary).min() >= 0.70)
            per_mwh = total.div(volume.sum())
            passed = (coverage_passed and total.hybrid > 0 and total.hybrid >= 1.15 * total[best]
                      and per_mwh.hybrid >= 1.05 * per_mwh[best] and successes >= 6 and lo > 0)
            print("Decision:", passed, "coverage:", coverage_passed, "strongest baseline:", best,
                  "difference EUR/day:", round(difference.mean(), 2),
                  "95% interval:", [round(lo, 2), round(hi, 2)], "months beaten:", successes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path, help="Directory for raw Slovak OKTE JSON exports")
    parser.add_argument("--november-replication", action="store_true",
                        help="Score the 1–27 November 2026 replication with unchanged strategies")
    args = parser.parse_args()
    start, end = ("2026-11-01", "2026-11-27") if args.november_replication else (START, END)
    args.cache.mkdir(parents=True, exist_ok=True)
    evaluate(*load_prices(args.cache, end), start=start, end=end)
