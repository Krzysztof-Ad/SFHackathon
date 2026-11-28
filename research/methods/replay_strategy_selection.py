"""Replay past-only monthly model choices on the two English OTE market workbooks."""

import sys

import numpy as np
import pandas as pd

from replay_adaptive_strategies import estimates, neutral_pairs, positions
from replay_spread_models import observations, price_panels


def monthly_choices(daily):
    """Choose the highest cumulative cash through month start minus two days; return monthly outcomes."""
    records = []
    for start in pd.date_range("2026-04-01", "2026-11-01", freq="MS"):
        past = daily.loc[:start - pd.Timedelta(days=2)]
        choice = past.sum().idxmax()
        actual = daily.loc[start:start + pd.offsets.MonthEnd(0)]
        hindsight = actual.sum().idxmax()
        records.append((start, choice, hindsight, len(past), len(actual),
                        actual[choice].sum(), actual[hindsight].sum()))
    return pd.DataFrame(records, columns=["month", "pick", "oracle", "past_days", "test_days",
                                          "picked_net", "oracle_net"]).set_index("month")


def simultaneous_intervals(differences, block):
    """Return pointwise and family-wise bootstrap bands for paired average euros per day."""
    dates = differences.index
    starts = [i for i in range(len(dates) - block + 1)
              if (dates[i + block - 1] - dates[i]).days == block - 1]
    data = differences.to_numpy()
    n = len(data)
    count, remainder = divmod(n, block)
    # Sum whole weeks first; share identical sampled dates across every policy.
    sums = np.array([data[i:i + block].sum(axis=0) for i in starts])
    rng = np.random.default_rng(17)
    draws = sums[rng.integers(len(starts), size=(10000, count))].sum(axis=1)
    if remainder:
        tails = np.array([data[i:i + remainder].sum(axis=0) for i in starts])
        draws += tails[rng.integers(len(starts), size=len(draws))]
    draws /= n
    centered = draws - draws.mean(axis=0)
    se = draws.std(axis=0, ddof=1)
    maxima = np.max(np.abs(centered / se), axis=1)
    critical = np.quantile(maxima, .95)
    mean = data.mean(axis=0)
    return pd.DataFrame({"delta": mean, "individual_low": mean - np.quantile(centered, .975, axis=0),
                         "individual_high": mean - np.quantile(centered, .025, axis=0),
                         "family_low": mean - critical * se, "family_high": mean + critical * se},
                        index=differences.columns)


def report(daily, turnover, fee):
    """Print picked, oracle and fixed-rule results, with a dependence-aware comparison to the mean."""
    choices = monthly_choices(daily)
    test = daily.loc["2026-04-01":]
    picks = choices["pick"].reindex(test.index.to_period("M").to_timestamp()).to_numpy()
    column = daily.columns.get_indexer(picks)
    selected = pd.Series(test.to_numpy()[np.arange(len(test)), column], index=test.index)
    traded = turnover.loc[test.index]
    print("Fee EUR/MWh", fee, "\n", choices.round(2).to_string())
    cash = test.assign(monthly_pick=selected)
    traded = traded.assign(monthly_pick=traded.to_numpy()[np.arange(len(test)), column])
    cumulative = cash.cumsum()
    summary = pd.DataFrame({"net": cash.sum(), "MWh": traded.sum(), "worst": cash.min(),
                            "drawdown": (cumulative.cummax().clip(lower=0) - cumulative).max()})
    print(summary.round(2).to_string())
    print("Monthly hindsight sum", round(choices.oracle_net.sum(), 2))
    diffs = test.drop(columns="slot").sub(test.slot, axis=0)
    for block in [7, 14]:
        print("Paired euro/day differences vs slot; block length", block)
        print(simultaneous_intervals(diffs, block).round(2).to_string())


if __name__ == "__main__":
    auction, intraday = price_panels(sys.argv[1:])
    rows = observations(auction, intraday)
    eligible = rows.pivot(index="day", columns="period", values="spread").reindex_like(auction).notna()
    signals = estimates(auction, intraday, eligible)
    policies = positions(signals, 2)
    delayed = neutral_pairs(signals["slot"].shift(1), 2)
    mask = eligible.loc["2026-01-01":"2026-11-25"]
    mask = mask[mask.all(axis=1)]
    marks = (intraday - auction).loc[mask.index]
    gross = pd.DataFrame({key: (pos.loc[mask.index] * marks).sum(axis=1) for key, pos in policies.items()})
    volume = pd.DataFrame({key: pos.loc[mask.index].abs().sum(axis=1) for key, pos in policies.items()})
    for fee in [2, 10]:
        report(gross - fee * volume, volume, fee)
        print("Matched-pair information delay: period, MWh, delayed net, ordinary net")
        for first, last in [("2026-01", "2026-07"), ("2026-08", "2026-10"), ("2026-11", "2026-11")]:
            target = marks.loc[first:last]
            p = delayed.loc[target.index]
            print(first, last, int(p.abs().sum().sum()), round((p * target - fee * p.abs()).sum().sum(), 2),
                  round((gross.pairs_slot - fee * volume.pairs_slot).loc[first:last].sum(), 2))
