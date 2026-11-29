"""Reconstruct the pinned V3 spread head. Invoke with the f0b3bba package environment."""

import argparse
from pathlib import Path

import pandas as pd

from sfhackathon import strategy as v3

from stale_lag_forecasts import load_inputs


def later_forecasts(combined):
    """Re-fit monthly on completed prior labels, then withhold D−1 rows on each day."""
    rows = []
    for month in pd.date_range("2026-01-01", "2026-04-01", freq="MS", tz="UTC"):
        first = max(month, pd.Timestamp("2026-01-23", tz="UTC"))
        last = min(month + pd.offsets.MonthBegin(1), pd.Timestamp("2026-04-15", tz="UTC"))
        train = combined[combined.index + pd.Timedelta(hours=1) <= month - pd.Timedelta(hours=12)]
        model = v3.fit_settlement(train)
        for day in pd.date_range(first, last, inclusive="left"):
            one = pd.Timedelta(days=1)
            target = combined[(combined.index >= day) & (combined.index < day+one)]
            stale = combined[(combined.index >= day-22*one) & (combined.index < day-one)]
            da, spread, _ = v3.predict_components(model, target, history_context=stale)
            rows.append(pd.DataFrame({"da_stale":da, "sp_stale":spread}, index=target.index))
    return pd.concat(rows)


def historic_forecasts():
    """Fit native V3 at January 2024's first gate and predict 2024 on archive gate inputs."""
    archive = next(p for p in v3.CACHE.iterdir() if (p/"prices_hourly").exists())
    raw = v3.indexed(pd.read_parquet(archive/"prices_hourly"))
    x = v3.attach_revisions(v3.attach_commodities(raw,v3.load_commodities(archive)),v3.load_revisions(archive))
    first = pd.Timestamp("2024-01-01",tz="UTC")
    model = v3.fit_settlement(x[x.index+pd.Timedelta(hours=1)<=first-pd.Timedelta(hours=12)])
    test = x[x.index.year==2024]
    da, spread, _ = v3.predict_components(model,test,history_context=x)
    return pd.DataFrame({"da_stale":da,"sp_stale":spread,
                         "spread":test[v3.SETTLE]-test[v3.CLEAR]},index=test.index)


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("later",type=Path)
    a=p.parse_args()
    later_forecasts(load_inputs()).to_parquet(a.later)
    historic_forecasts().to_parquet(a.archive)
