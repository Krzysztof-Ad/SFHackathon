"""Summarize all products and the rotating six-hour policy at the evaluated equal cap."""

import argparse
import pandas as pd
from frozen import DATA


def run(subset, days=False, end=None):
    for cap in (1, 5, 20):
        suffix = "" if cap == 20 else f"-{cap}mw"
        x = pd.read_parquet(DATA / f"scores-{subset}{suffix}.parquet")
        x = (
            x[x.method == "curves"]
            .pivot(index="t", columns="name", values="pnl")[["v3", "physical"]]
            .dropna()
        )
        if end:
            x = x[x.index.normalize() <= pd.Timestamp(end, tz="UTC")]
        for name, y in [
            ("full", x),
            (
                "rotating6",
                x[x.index.hour % 4 == [t.date().toordinal() % 4 for t in x.index]],
            ),
        ]:
            hourly = y.physical - y.v3
            daily = hourly.groupby(hourly.index.normalize()).sum()
            if days:
                for date, profit in daily.items():
                    print(cap, name, str(date.date()), round(profit, 2))
            print(
                cap,
                name,
                "dates",
                str(daily.index[0].date()),
                str(daily.index[-1].date()),
                "hours",
                len(y),
                "physical",
                round(y.physical.sum(), 2),
                "v3",
                round(y.v3.sum(), 2),
                "delta",
                round(daily.sum(), 2),
                "median_day_diff",
                round(daily.median(), 2),
                "exclude_best_day",
                round(daily.sum() - daily.max(), 2),
                "days_won_tied_lost",
                (
                    int((daily > 0.01).sum()),
                    int((daily.abs() <= 0.01).sum()),
                    int((daily < -0.01).sum()),
                ),
                "last",
                round(daily.iloc[-1], 2),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("subset", choices=["forward", "history"])
    parser.add_argument("--days", action="store_true")
    parser.add_argument("--end")
    args = parser.parse_args()
    run(args.subset, args.days, args.end)
