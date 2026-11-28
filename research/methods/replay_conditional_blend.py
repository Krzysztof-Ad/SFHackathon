"""Learn the settlement-center blend and clearing-error coefficient only from previously settled days."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from replay_bid_size import benchmark_hours, cash
from scipy.optimize import lsq_linear


def daily_forecasts(folder, day):
    """Retrieve archived forecast clearing and direct spread for the requested gate."""
    src = folder / f"forward-{day}.parquet"
    if src.exists():
        proof = json.loads(src.with_suffix(".json").read_text())
        if (
            hashlib.sha256(src.read_bytes()).hexdigest() != proof["price_sha256"]
            or pd.Timestamp(proof["server_after_book"])
            >= pd.Timestamp(proof["deadline"])
            or pd.Timestamp(proof["gate"])
            != pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=12)
        ):
            raise ValueError(f"Invalid predeadline forecast for {day}")
    else:
        src = folder / "reconstructed.parquet"
    grid = pd.date_range(day, periods=24, freq="h", tz="UTC")
    data = pd.read_parquet(src, columns=["da", "sp4"]).reindex(grid)
    if not np.isfinite(data).all().all():
        raise ValueError(f"Missing clearing or spread forecast for {day}")
    return data


def weights(history):
    """Fit the convex weight and conditional clearing transmission on prior complete days."""
    train = pd.DataFrame(
        history, columns=["alternative", "auction_error", "settlement_error"]
    )
    target = train.settlement_error
    design = train[["alternative", "auction_error"]]
    fit = lsq_linear(design, target, bounds=([0, 0], [1, 0.8])).x
    plain = lsq_linear(design[["alternative"]], target, bounds=(0, 1)).x[0]
    return plain, *fit


def run(state, curves, start, stop, remove_team, clear_book):
    """Evaluate fixed midpoint, rolling settlement blend, and fill-conditioned quotes against V3."""
    items = {}
    for lo, hi in [
        (pd.Timestamp("2025-04-12"), pd.Timestamp("2025-05-11")),
        (pd.Timestamp("2025-05-16"), stop),
    ]:
        for hour, grid, bid, ask, buy, sell in benchmark_hours(
            state / "ledger.sqlite3",
            state / "trials",
            curves,
            lo.date(),
            hi.date(),
            remove_team,
        ):
            items.setdefault(hour.date(), []).append((hour, grid, bid, ask, buy, sell))
    history = {}
    rows = []
    for day, auctions in sorted(items.items()):
        gate = pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=12)
        # The previous delivery day is only half-settled. Use complete earlier days.
        prior = [
            d
            for d in sorted(history)
            if pd.Timestamp(d, tz="UTC") + pd.Timedelta(days=1) <= gate
        ][-28:]
        params = (
            weights([row for d in prior for row in history[d]])
            if len(prior) >= 14
            else None
        )
        forecasts = daily_forecasts(curves, day)
        history[day] = []
        for hour, grid, bid, ask, buy, sell in auctions:
            f = forecasts.loc[hour]
            center = (bid + ask) / 2
            if not np.isclose(ask - bid, 9, atol=0.00011):
                raise ValueError("Cannot recover a symmetric V3 center")
            alternative = f.da + f.sp4 - center
            history[day].append(
                (
                    alternative,
                    buy.day_ahead_price_eur_mwh - f.da,
                    buy.realised_price_eur_mwh - center,
                )
            )
            if day < start.date() or params is None:
                continue
            plain, w, beta = params
            for name, weight, slope in (
                ("V3", 0, 0),
                ("half", 0.5, 0),
                ("learned", plain, 0),
                ("conditional", w, beta),
            ):
                shift = (weight * alternative + slope * (center - f.da)) / (1 - slope)
                midpoint = center + np.clip(shift, -35, 35)
                half = 4.5 / (1 - slope)
                bl, sl = round(midpoint - half, 4), round(midpoint + half, 4)
                # Outside-floor buys and outside-cap sells are skipped by the production validator.
                bf, sf = 20 * int(bl >= -500), 20 * int(sl <= 1200)
                total, pnl, feedback = cash(
                    grid, min(bl, 1200), max(sl, -500), bf, sf, buy, sell, clear_book
                )
                rows.append((hour, name, weight, slope, total, pnl, feedback))
    return pd.DataFrame(
        rows, columns=["hour", "model", "weight", "beta", "mwh", "pnl", "feedback"]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("thermal_source", type=Path)
    parser.add_argument("curves", type=Path)
    parser.add_argument("start", type=pd.Timestamp)
    parser.add_argument("stop", type=pd.Timestamp)
    parser.add_argument(
        "--state", type=Path, default=Path.home() / ".local/state/sfhackathon/live"
    )
    args = parser.parse_args()
    sys.path.insert(0, str(args.thermal_source / "research/methods/thermal_gate"))
    from auction import clear_book, remove_team

    x = run(args.state, args.curves, args.start, args.stop, remove_team, clear_book)
    for a, b in [
        ("2025-05-16", "2025-06-01"),
        ("2025-06-01", "2025-07-01"),
        ("2025-07-01", str(args.stop.date())),
    ]:
        y = x[(x.hour >= a) & (x.hour < b)]
        if y.empty:
            continue
        g = y.groupby("model")
        table = g[["pnl", "feedback", "mwh"]].sum()
        daily = y.groupby([y.hour.dt.date, "model"]).pnl.sum().unstack()
        delta = daily.sub(daily.V3, axis=0)
        table["worst"] = daily.min()
        table["lift_ex_best_two"] = delta.sum() - delta.apply(
            lambda z: z.nlargest(2).sum()
        )
        table["weight"] = g.weight.mean()
        table["beta"] = g.beta.mean()
        print(a, b, len(daily), "days", table.round(2).to_string(), sep="\n")
