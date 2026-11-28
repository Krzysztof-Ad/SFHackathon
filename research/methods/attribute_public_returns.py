"""Attribute public leaderboard returns to frozen books and transparent market exposures."""

import argparse
import json
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd
from scipy.optimize import minimize


def public_windows(marks, scores, market, start, end):
    """Pair each verified complete scoreboard interval with equal-date benchmark returns."""
    books = scores[scores.cap.eq(60)].pivot(index="time", columns="model", values="pnl")
    factors = books[["v3_native", "v5_no_trail_native"]].rename(
        columns={"v3_native": "V3", "v5_no_trail_native": "physical"}
    )
    spread = market.settlement - market.day_ahead
    factors["long"] = 60 * spread
    factors["short"] = -60 * spread
    morning = (factors.index.hour >= 6) & (factors.index.hour < 12)
    afternoon = (factors.index.hour >= 12) & (factors.index.hour < 18)
    factors["morning_long"] = factors.long.where(morning, 0)
    factors["morning_long_afternoon_short"] = (
        factors.morning_long + factors.short.where(afternoon, 0)
    )
    paired = []
    for cutoff, row in marks.loc[start:end].iterrows():
        hours = int(row.n * 24)
        if hours not in (24, 48):
            continue
        window = pd.date_range(end=cutoff, periods=hours + 1, freq="h")[:-1]
        f = factors.reindex(window)
        if f.isna().any().any():
            continue
        paired.append(pd.concat((row, f.sum())).rename(cutoff))
    return pd.DataFrame(paired), list(factors.columns)


def fit_weights(x, y):
    """Fit nonnegative style weights summing to at most one and a daily residual mean."""
    xm, ym = x.mean(axis=0), y.mean()
    a, b = (x - xm) / 10000, (y - ym) / 10000

    def loss(w):
        return np.mean((a @ w - b) ** 2) + 0.01 * (w @ w)

    fit = minimize(
        loss,
        np.zeros(x.shape[1]),
        bounds=[(0, 1)] * x.shape[1],
        constraints={"type": "ineq", "fun": lambda w: 1 - w.sum()},
        tol=1e-11,
    )
    if not fit.success:
        raise ValueError(fit.message)
    return fit.x, ym - xm @ fit.x


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "marks",
        type=Path,
        help="Reconciled team scoreboard intervals with an end timestamp and n days",
    )
    p.add_argument(
        "scores",
        type=Path,
        help="Hourly V5 forward replay from thermal_gate/v5_score.py",
    )
    p.add_argument("ledger", type=Path)
    p.add_argument("--end", default="2025-10-16 12:00")
    p.add_argument("--split", default="2025-09-30 12:00")
    p.add_argument(
        "--teams",
        nargs="+",
        default=["aLLMighty aLLMonds", "gex", "Els Quantre Fantàstics"],
    )
    args = p.parse_args()
    with sqlite3.connect(args.ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        market = pd.read_sql(
            "select delivery_utc,day_ahead,settlement from live_market", db
        )
    market.index = pd.to_datetime(market.pop("delivery_utc"), utc=True)
    marks = pd.read_csv(args.marks, index_col="end", parse_dates=["end"])
    frame, cols = public_windows(
        marks, pd.read_parquet(args.scores), market, "2025-07-31", args.end
    )
    train = frame.index <= pd.Timestamp(args.split, tz="UTC")
    print(
        "Intervals in estimation and evaluation:", int(train.sum()), int((~train).sum())
    )
    for team in args.teams:
        y = frame[team] / frame.n
        for name, factors in (
            ("own", ["V3"]),
            ("directional", ["long", "short"]),
            ("all", cols),
        ):
            x = frame[factors].div(frame.n, axis=0)
            w, offset = fit_weights(x[train].to_numpy(), y[train].to_numpy())
            target = y[~train]
            pred = x[~train] @ w + offset
            err = pred - target
            r2 = 1 - (err**2).sum() / ((target - target.mean()) ** 2).sum()
            print(
                team,
                name,
                "MAE",
                round(err.abs().mean()),
                "R2",
                round(r2, 3),
                "correlation",
                round(target.corr(pred), 3),
                "daily intercept",
                round(offset),
                "weights",
                json.dumps({k: round(v, 2) for k, v in zip(factors, w) if v > 0.005}),
            )
