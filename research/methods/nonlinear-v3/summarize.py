"""Separate forecast direction, incremental fills, clearing impact and full-cap coverage."""

import argparse
from pathlib import Path
import numpy as np
import pandas as pd
from score import METHODS


def summarize(path):
    """Write per-policy results by ex-post market state and signal correctness on matched auctions."""
    data = pd.read_parquet(path).set_index("hour")
    days = data.index.normalize()
    daily = (
        data[list(METHODS) + ["settle", "observed_clear"]]
        .groupby(days)
        .agg(
            {**{m: "sum" for m in METHODS}, "settle": "mean", "observed_clear": "mean"}
        )
    )
    daily["premium"] = daily.settle - daily.observed_clear
    daily.to_csv(
        path.with_suffix(".daily.csv"), index_label="delivery", float_format="%.6f"
    )
    top = daily.settle >= daily.settle.quantile(0.8)
    bottom = daily.settle <= daily.settle.quantile(0.2)
    subsets = {
        "all": data,
        "high_settlement": data[days.isin(daily[top].index)],
        "low_settlement": data[days.isin(daily[bottom].index)],
        "spread_above_10": data[days.isin(daily[daily.premium > 10].index)],
        "spread_below_minus10": data[days.isin(daily[daily.premium < -10].index)],
    }
    subsets.update(
        {month: frame for month, frame in data.groupby(data.index.strftime("%Y-%m"))}
    )
    rows = []
    for subset, frame in subsets.items():
        valid = frame.signal.abs() > 15
        sign = np.sign(frame.signal)
        actual_sp = frame.settle - frame.native_clear
        right = valid & (actual_sp * sign > 0)
        for m in METHODS:
            net = frame[m + "_net"]
            delta = net - frame.native_net
            changed = delta.abs()
            lift = frame[m] - frame.native
            feedback = frame[m + "_feedback"] - frame.native_feedback
            added_position_cash = delta * actual_sp
            entry_effect = net * (frame.native_clear - frame[m + "_clear"])
            if not np.allclose(added_position_cash + entry_effect, lift, atol=0.000001):
                raise ValueError("Cash decomposition mismatch")
            favored = sign * net
            gross_day = lift.groupby(frame.index.normalize()).sum()
            cost_day = (lift - 5 * changed).groupby(frame.index.normalize()).sum()
            rows.append(
                dict(
                    sample=subset,
                    policy=m,
                    days=frame.index.normalize().nunique(),
                    hours=len(frame),
                    triggers=valid.sum(),
                    right_sign_forecasts=right.sum(),
                    pnl=frame[m].sum(),
                    lift=lift.sum(),
                    ex2=gross_day.sum() - gross_day.nlargest(2).sum(),
                    changed_mwh=changed.sum(),
                    stress5=(lift - 5 * changed).sum(),
                    stress5_ex2=cost_day.sum() - cost_day.nlargest(2).sum(),
                    feedback=feedback.sum(),
                    feedback_stress5=(feedback - 5 * changed).sum(),
                    correct_fill_cash=added_position_cash.clip(lower=0).sum(),
                    wrong_fill_cash=added_position_cash.clip(upper=0).sum(),
                    entry_impact=entry_effect.sum(),
                    changed_hours=changed.gt(0.0001).sum(),
                    correct_changed_hours=added_position_cash.gt(0.00001).sum(),
                    wrong_changed_hours=added_position_cash.lt(-0.00001).sum(),
                    favored_mw=favored[valid].mean(),
                    any_favored_share=favored[valid].gt(0.0001).mean(),
                    share_at_48=favored[valid].ge(47.9999).mean(),
                    share_at_60=favored[valid].ge(59.9999).mean(),
                    right_share_at_48=favored[right].ge(47.9999).mean(),
                    right_share_at_60=favored[right].ge(59.9999).mean(),
                    queue_width=frame[m + "_queue"].max(),
                )
            )
    pd.DataFrame(rows).to_csv(
        path.with_suffix(".summary.csv"), index=False, float_format="%.7f"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scores", type=Path, nargs="+")
    args = p.parse_args()
    for path in args.scores:
        summarize(path)
