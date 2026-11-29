"""Summarize repricing only the first sell rung for two UTC-defined evaluation periods and full history."""

import argparse
from pathlib import Path

import pandas as pd

from morning_sell_report import public_windows


def summarize(frame):
    """Report book cash, per-day outlier sensitivity, short-side cash and changed net MWh."""
    rows = []
    periods = {
        "all": frame,
        "through_february": frame[frame.hour < "2026-03-01"],
        "march": frame[(frame.hour >= "2026-03-01") & (frame.hour < "2026-04-01")],
        "april_1_7": frame[frame.hour >= "2026-04-01"],
    }
    for period, block in periods.items():
        for (window, index), group in block.groupby(["window", "fraction"]):
            daily = group.groupby(group.hour.dt.date).sum(numeric_only=True)
            v = daily.sum()
            rows.append(dict(
                period=period, window=window, destination_index=index,
                days=len(daily), native=v.native, modified=v.native+v.gain,
                fixed_gain=v.gain, feedback_gain=v.feedback_gain, stress=v.stress,
                feedback_stress=v.feedback_stress, changed_mwh=v.changed,
                ex2=v.gain-daily.gain.nlargest(2).sum(),
                feedback_ex2=v.feedback_gain-daily.feedback_gain.nlargest(2).sum(),
                wins=int((daily.gain>0.01).sum()), positive=v.positive_to_50+v.above_50,
                high_spread=v.above_50, negative=v.negative,
                native_short_positive=v.native_short_positive, native_short_negative=v.native_short_negative,
            ))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("hourly","boards","summary","windows"):
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    data = pd.read_parquet(args.hourly)
    summarize(data).to_csv(args.summary,index=False,float_format="%.4f")
    public_windows(data,args.boards).rename(columns={"sell_fraction":"destination_index"}).to_csv(
        args.windows,index=False,float_format="%.4f")
