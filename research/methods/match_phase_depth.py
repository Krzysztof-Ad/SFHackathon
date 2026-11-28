"""Match settled 60 MW products to earlier 20 MW auctions by UTC hour and gate utilization."""

import argparse
import sys
from pathlib import Path

import pandas as pd
from phase_depth import measure, physical_marks


def profile(ledger, curves, start, stop, model, component_errors, weighted):
    """Attach pre-auction demand, renewable and thermal outlooks to released depth observations."""
    market = physical_marks(ledger, start, stop, model, component_errors)
    residual = (
        weighted(market, "load")[0]
        - weighted(market, "wind")[0]
        - weighted(market, "solar")[0]
    )
    depth = measure(ledger, curves, start, stop, model, component_errors)
    depth["util"] = (
        residual / market.thermal_announced_mw.where(market.thermal_announced_mw > 0)
    ).reindex(depth.index)
    return depth


def match(earlier, later):
    """Select three nearest prior-phase utilization observations per hour, all within five points."""
    measurements = ["buy60", "sell60", "buy240", "sell240", "physical_residual"]
    rows = []
    for stamp, product in later.iterrows():
        candidates = earlier[earlier.index.hour == stamp.hour]
        distances = (candidates.util - product.util).abs().dropna().nsmallest(3)
        if len(distances) < 3 or distances.max() > 0.05:
            continue
        for control, distance in distances.items():
            for metric in measurements:
                rows.append(
                    (
                        stamp,
                        control,
                        distance,
                        metric,
                        product[metric],
                        earlier.at[control, metric],
                    )
                )
    return pd.DataFrame(
        rows,
        columns=[
            "later_hour",
            "earlier_hour",
            "util_distance",
            "metric",
            "later",
            "earlier",
        ],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("thermal_source", type=Path)
    p.add_argument("curves", type=Path)
    p.add_argument("start_20", type=pd.Timestamp)
    p.add_argument("start_60", type=pd.Timestamp)
    p.add_argument("stop_60", type=pd.Timestamp)
    p.add_argument(
        "--ledger",
        type=Path,
        default=Path.home() / ".local/state/sfhackathon/live/ledger.sqlite3",
    )
    a = p.parse_args()
    sys.path.insert(0, str(a.thermal_source / "research/methods/thermal_gate"))
    from frozen import load_model
    from physical import error, v

    model = load_model("physical.pkl")[0]
    lo, split, hi = (d.date() for d in (a.start_20, a.start_60, a.stop_60))
    earlier = profile(a.ledger, a.curves, lo, split, model, error, v._da_weighted)
    later = profile(a.ledger, a.curves, split, hi, model, error, v._da_weighted)
    paired = match(earlier, later)
    print(
        "Matched",
        paired.later_hour.nunique(),
        "of",
        len(later),
        "hours; unique controls",
        paired.earlier_hour.nunique(),
    )
    print("Mean utilization difference", round(paired.util_distance.mean(), 4))
    print(paired.groupby("metric")[["later", "earlier"]].mean().round(2).to_string())
