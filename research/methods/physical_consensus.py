"""Compare structural/direct spread agreement as a rule for routing 20 MW orders.

Pass the thermal-gate scorer's directory containing its two 20 MW score files
and the frozen hourly forecasts. All monetary quantities printed are euros.
"""

import argparse
from pathlib import Path

import pandas as pd


def compare(directory: Path, sample: str, end: str) -> None:
    """Report replay cash, adverse fill costs and daily risk for matched full UTC days."""
    if sample == "history":
        quotes = pd.read_parquet(directory / "physical-reconstructed.parquet")
    else:
        quotes = pd.concat(
            pd.read_parquet(path) for path in sorted(directory.glob("forward-*.parquet"))
        )
    scores = pd.read_parquet(directory / f"scores-{sample}.parquet")
    scores = scores.loc[scores.method.eq("curves") & scores.name.isin(["physical", "v3"])]
    pairs = scores.pivot(index="t", columns="name", values=["pnl", "mwh"]).dropna()
    pairs.columns = ["_".join(column) for column in pairs.columns]
    pairs = pairs.sort_index().loc[:end].join(
        quotes[["sp2", "sp2physical"]].dropna(), how="inner", validate="one_to_one"
    )
    hours = pairs.groupby(pairs.index.normalize()).pnl_v3.transform("size")
    pairs = pairs.loc[hours.eq(24)]
    if pairs.empty:
        raise ValueError("No matching complete days")

    # The stored blend is exactly half structural and half direct spread.
    structural = pairs.sp2physical
    direct = 2 * pairs.sp2 - structural
    agree = structural * direct > 0
    day = pairs.index.normalize()
    baseline = pairs.pnl_v3.groupby(day).sum()
    print(sample, day.min().date(), day.max().date(), "agreeing hours", agree.sum(), "/", len(pairs))
    policies = {
        "v3": pd.Series(False, index=pairs.index),
        "physical": pd.Series(True, index=pairs.index),
        "physical_on_agreement": agree,
        "physical_on_disagreement": ~agree,
    }
    for label, use_physical in policies.items():
        cash = pairs.pnl_physical.where(use_physical, pairs.pnl_v3)
        volume = pairs.mwh_physical.where(use_physical, pairs.mwh_v3)
        daily = cash.groupby(day).sum()
        delta = daily - baseline
        print(label, {
            "gross": round(cash.sum()),
            "stress5": round((cash - 5 * volume).sum()),
            "stress15": round((cash - 15 * volume).sum()),
            "worst_day": round(daily.min()),
            "delta_without_best_day": round(delta.sum() - delta.max()),
            "wins": int((delta > 0.01).sum()),
            "losses": int((delta < -0.01).sum()),
        })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--through", required=True, help="Last delivery day inclusive, YYYY-MM-DD")
    args = parser.parse_args()
    for window in ("history", "forward"):
        compare(args.directory, window, args.through)
