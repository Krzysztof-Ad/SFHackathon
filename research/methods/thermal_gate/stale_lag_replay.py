"""Score a gate-input refresh on recorded native V3 ladders and write daily EUR results."""

import argparse
import json
import sqlite3
from pathlib import Path

import pandas as pd

from v5_score import clear_many, strip


def score(ledger, curve_folder, reconstruction_path):
    """Replay native books in the original snapshot and the next seven completed days."""
    cohort = pd.read_csv(Path(__file__).with_name("stale_lag_daily.csv"), usecols=["date", "post_snapshot"])
    sample = cohort.set_index("date").post_snapshot.to_dict()
    reconstruction = pd.read_parquet(reconstruction_path)
    shift = (
        reconstruction.da_fresh + reconstruction.sp_fresh
        - reconstruction.da_stale - reconstruction.sp_stale
    )
    frame = score_hours(ledger, curve_folder, sample, shift)
    return frame.groupby(["date", "post_snapshot"]).agg(
        hours=("shift", "size"), mean_fair_shift=("shift", "mean"), native_eur=("base_eur", "sum"),
        refresh_eur=("refresh_eur", "sum"), changed_net_mwh=("changed_mwh", "sum"),
        stressed_lift_eur=("stressed_lift_eur", "sum"),
    )


def score_hours(ledger, curve_folder, sample, shift):
    """Return hourly EUR marks after shifting every native rung by the supplied EUR/MWh."""
    records = []
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for (raw,) in db.execute(
            "SELECT data FROM results WHERE complete=1 "
            "AND round_id NOT IN (SELECT round_id FROM trial_rounds)"
        ):
            result = json.loads(raw)
            if not result or result.get("voided_by") or len(result["orders"]) != 480:
                continue
            orders = pd.DataFrame(result["orders"])
            orders["time"] = pd.to_datetime(orders.delivery_utc, utc=True)
            day = orders.time.min().date()
            if str(day) not in sample:
                continue
            if not orders.volume_mw.eq(6).all():
                raise ValueError(f"Expected 6 MW native rungs on {day}")
            tomorrow = day + pd.Timedelta(days=1)
            curves = pd.read_parquet(curve_folder / f"curves-{day}-{tomorrow}.parquet")
            curves = curves.groupby("delivery_utc")
            for hour, actual in orders.groupby("time"):
                grid = strip(curves.get_group(hour), actual)
                buy, sell = actual[actual.side.eq("buy")], actual[actual.side.eq("sell")]
                change = shift.at[hour]
                bids = (buy.price_eur_mwh.to_numpy() + change).clip(-500, 1200).round(4)
                asks = (sell.price_eur_mwh.to_numpy() + change).clip(-500, 1200).round(4)
                price, bf, sf = clear_many(
                    *grid, bids, buy.volume_mw.to_numpy(), asks, sell.volume_mw.to_numpy()
                )
                net = bf - sf
                changed = abs(net - (buy.filled_mw.sum() - sell.filled_mw.sum()))
                base = actual.pnl_eur.sum()
                cash = net * (actual.realised_price_eur_mwh.iloc[0] - price)
                actual_net = buy.filled_mw.sum() - sell.filled_mw.sum()
                feedback = -0.0187 * net * (net - actual_net)
                records.append((hour, day, sample[str(day)], change, base, cash, changed,
                                cash - base - 5 * changed, feedback))
    return pd.DataFrame(records, columns=[
        "hour", "date", "post_snapshot", "shift", "base_eur", "refresh_eur", "changed_mwh",
        "stressed_lift_eur", "feedback_effect_eur"
    ])



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ledger", "curve_folder", "reconstruction", "daily_csv"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    score(args.ledger, args.curve_folder, args.reconstruction).to_csv(
        args.daily_csv, float_format="%.8f"
    )
