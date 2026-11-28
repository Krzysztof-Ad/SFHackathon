"""Compare unilateral price impact across forecast liquidity regimes."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from replay_v3_allocation_curves import CURVES, EMPTY, clear_many
from v3_allocation_ladders import gate_slope


def impacts(archive):
    """Return hour, MW, slope prior and mean directional auction impact in EUR/MWh."""
    outlook = pd.read_parquet(archive / "prices_hourly").set_index("delivery_utc")
    slope = pd.Series(gate_slope(outlook), index=outlook.index)
    rows = []
    for path in sorted((archive / "day_ahead_curves").glob("202*.parquet")):
        curves = pd.read_parquet(path)
        for stamp, hour in curves.groupby("delivery_utc", sort=False):
            p, s, d = hour[CURVES].to_numpy().T
            for cap in (60, 180):
                size = np.array([cap])
                buy, _, _ = clear_many(p, s, d, np.array([np.inf]), size, EMPTY, EMPTY)
                sell, _, _ = clear_many(p, s, d, EMPTY, EMPTY, np.array([-np.inf]), size)
                rows.append((stamp, cap, slope.at[stamp], (buy - sell) / 2))
    return pd.DataFrame(rows, columns=["time", "mw", "slope", "impact"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    frame = impacts(args.archive)
    result = frame.groupby([frame.time.dt.year, "mw", "slope"]).impact.agg(
        count="size",
        mean="mean",
        median="median",
        p90=lambda values: values.quantile(0.9),
        p99=lambda values: values.quantile(0.99),
    )
    print(result.round(3).to_string())


if __name__ == "__main__":
    main()
