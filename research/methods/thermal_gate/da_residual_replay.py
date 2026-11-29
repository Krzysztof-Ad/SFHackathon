"""Replay V3 with only its forecast clearing-price residual carried into native limits."""

import argparse
import sqlite3
from pathlib import Path

import pandas as pd

from stale_lag_replay import score_hours


def corrections(ledger, reconstruction):
    """Shift by 45% of yesterday's mean DA residual and 35% of the past week's same-hour residual."""
    forecast = pd.read_parquet(reconstruction).da_stale
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        prices = pd.read_sql(
            "SELECT delivery_utc, day_ahead FROM live_market WHERE voided_by IS NULL",
            db, index_col="delivery_utc",
        ).day_ahead
    prices.index = pd.to_datetime(prices.index, utc=True)
    hours = pd.date_range(forecast.index.min(), forecast.index.max(), freq="h")
    residual = prices.reindex(hours) - forecast.reindex(hours)
    by_day = pd.DataFrame({"date": hours.normalize(), "hour": hours.hour, "error": residual.values})
    daily = by_day.pivot(index="date", columns="hour", values="error")
    prior = daily.shift(1)
    day_mean = prior.mean(axis=1).where(prior.notna().all(axis=1))
    shift = (0.35 * prior.rolling(7, min_periods=7).mean()).add(0.45 * day_mean, axis=0)
    shift = pd.Series(shift.to_numpy().ravel(), index=hours).fillna(0.0)
    return shift, residual


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("ledger", "curves", "reconstruction", "daily_csv"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    cohort = pd.read_csv(Path(__file__).with_name("stale_lag_daily.csv"))
    sample = cohort.set_index("date").post_snapshot.to_dict()
    shift, error = corrections(args.ledger, args.reconstruction)
    x = score_hours(args.ledger, args.curves, sample, shift)
    x["lift"] = x.refresh_eur - x.base_eur
    x["mae_before"] = error.abs().reindex(x.hour).to_numpy()
    x["mae_after"] = (error - shift).abs().reindex(x.hour).to_numpy()
    x["feedback_lift"] = x.lift + x.feedback_effect_eur
    x["feedback_stress"] = x.feedback_lift - 5*x.changed_mwh
    x.groupby(["date", "post_snapshot"]).agg(
        hours=("hour", "size"), mean_shift=("shift", "mean"),
        mae_before=("mae_before", "mean"), mae_after=("mae_after", "mean"),
        native_eur=("base_eur", "sum"), gain_eur=("lift", "sum"), changed_mwh=("changed_mwh", "sum"),
        gain_after_stress=("stressed_lift_eur", "sum"), gain_after_feedback=("feedback_lift", "sum"),
        gain_after_feedback_stress=("feedback_stress", "sum"),
    ).to_csv(args.daily_csv, float_format="%.8f")
