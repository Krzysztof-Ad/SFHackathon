"""Attribute Czech OTE index-replay cash by delivery day, hour and quarter."""

import argparse

import numpy as np
import pandas as pd

from replay_adaptive_strategies import block_interval, neutral_pairs, signed_trades
from replay_spread_models import observations, price_panels


WINDOWS = (
    ("Jan–Jul", "2026-01-01", "2026-07-31"),
    ("Aug–Oct", "2026-08-01", "2026-10-31"),
    ("Nov 2–25", "2026-11-02", "2026-11-25"),
    ("Jan–Feb", "2026-01-01", "2026-02-28"),
    ("Mar–May", "2026-03-01", "2026-05-31"),
    ("Jun–Jul", "2026-06-01", "2026-07-31"),
    ("Aug", "2026-08-01", "2026-08-31"),
    ("Sep–Oct", "2026-09-01", "2026-10-31"),
)


def hour_pairs(signal, hurdle):
    """Return signed 1 MWh orders at each hour's extrema if both clear ±hurdle in €/MWh."""
    highs = signal.argmax(axis=2)
    lows = signal.argmin(axis=2)
    eligible = (signal.max(axis=2) > hurdle) & (signal.min(axis=2) < -hurdle)
    slots = np.arange(4)
    return ((highs[..., None] == slots).astype(int) - (lows[..., None] == slots)) * eligible[..., None]


def attribution(position, spread):
    """Return day-level volumes, three gross cash terms, and gross cash under rotated orders."""
    hour_mean = spread.mean(axis=2, keepdims=True)
    day_mean = hour_mean.mean(axis=1, keepdims=True)
    sum_quarters = (1, 2)
    return pd.DataFrame({
        "MWh": np.abs(position).sum(axis=sum_quarters),
        "day": (position * day_mean).sum(axis=sum_quarters),
        "hour": (position * (hour_mean - day_mean)).sum(axis=sum_quarters),
        "quarter": (position * (spread - hour_mean)).sum(axis=sum_quarters),
        **{
            f"rot{offset}": (np.roll(position, offset, axis=2) * spread).sum(axis=sum_quarters)
            for offset in range(4)
        },
    })


def report(daily, label, start, end, intervals):
    """Print window totals in MWh and EUR and optional quarter-cash intervals in EUR/day."""
    rows = {}
    for (hurdle, policy), data in daily.items():
        selected = data.loc[start:end]
        totals = selected.sum()
        mwh = totals.MWh
        rotation_average = totals[["rot0", "rot1", "rot2", "rot3"]].mean()
        row = {
            **totals,
            "net2": totals.rot0 - 2 * mwh,
            "net10": totals.rot0 - 10 * mwh,
            "avg_net": rotation_average - hurdle * mwh,
        }
        if intervals:
            lo, hi = block_interval(selected.quarter)
            row.update(q_per_day=selected.quarter.mean(), q_lo=lo, q_hi=hi)
        rows[(hurdle, policy)] = row
    print(f"\n{label} | {start} to {end} | {len(selected)} complete days")
    print(pd.DataFrame.from_dict(rows, orient="index").round(2).to_string())


def within_hour(panel):
    """Return a Prague price panel in €/MWh after subtracting each four-quarter mean."""
    prices = panel.to_numpy().reshape(-1, 24, 4)
    centered = prices - prices.mean(axis=2, keepdims=True)
    return pd.DataFrame(centered.reshape(-1, 96), index=panel.index, columns=panel.columns)


def clock_profile(auction, intraday, dates, start, end):
    """Print ex-post price residual RMS in €/MWh and intraday-on-auction slope."""
    auction_residual = auction.loc[dates].loc[start:end].to_numpy()
    intraday_residual = intraday.loc[dates].loc[start:end].to_numpy()
    da_rms = np.sqrt(np.mean(auction_residual ** 2))
    id_rms = np.sqrt(np.mean(intraday_residual ** 2))
    beta = np.mean(auction_residual * intraday_residual) / da_rms ** 2
    print(f"Within-hour residual RMS DA={da_rms:.2f} IM={id_rms:.2f} EUR/MWh, "
          f"IM/DA={id_rms/da_rms:.3f}, IM-on-DA slope={beta:.3f}")


def main():
    """Read two OTE workbooks and print the attribution for fixed evaluation windows."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbooks", nargs=2)
    auction, intraday = price_panels(parser.parse_args().workbooks)
    rows = observations(auction, intraday)
    eligible = rows.groupby("day").period.nunique()
    if not eligible.eq(96).all():
        raise ValueError("Attribution and rotations require complete Prague days with 96 quarters.")
    dates = eligible.index[eligible.index >= "2026-01-01"]
    spread = intraday - auction
    past = spread.shift(2)
    mean = past.rolling(28, min_periods=20).mean().loc[dates]
    median = past.rolling(28, min_periods=20).median().loc[dates]
    week = spread.shift(7).loc[dates]
    marks = spread.loc[dates].to_numpy().reshape(-1, 24, 4)
    auction_residual = within_hour(auction)
    intraday_residual = within_hour(intraday)
    auction_within = auction_residual.loc[dates].to_numpy().reshape(-1, 24, 4)
    flat_intraday = -auction_residual.shift(2).rolling(28, min_periods=20).mean().loc[dates]

    daily = {}
    for hurdle in (2, 10):
        positions = {
            "mean": signed_trades(mean, hurdle),
            "median": signed_trades(median, hurdle),
            "week": signed_trades(week, hurdle),
            "daily pairs": neutral_pairs(mean, hurdle),
        }
        orders = {name: panel.to_numpy().reshape(-1, 24, 4) for name, panel in positions.items()}
        orders["hour pairs"] = hour_pairs(mean.to_numpy().reshape(-1, 24, 4), hurdle)
        orders["flat IM hour pairs"] = hour_pairs(flat_intraday.to_numpy().reshape(-1, 24, 4), hurdle)
        for name, position in orders.items():
            data = attribution(position, marks).set_axis(dates)
            data["auction_quarter"] = -(position * auction_within).sum(axis=(1, 2))
            data["intraday_quarter"] = data.quarter - data.auction_quarter
            daily[(hurdle, name)] = data
            # These diagnostics expose any misalignment between the additive and rotated totals.
            reconstruction = data[["day", "hour", "quarter"]].sum(axis=1)
            neutral_rotation = data[["rot0", "rot1", "rot2", "rot3"]].mean(axis=1)
            print(f"€{hurdle} {name}: max daily reconstruction gap "
                  f"€{(reconstruction - data.rot0).abs().max():.9f}, "
                  f"max daily rotation-average gap "
                  f"€{(neutral_rotation - data.day - data.hour).abs().max():.9f}, "
                  f"max |net day/hour MWh| "
                  f"{np.abs(position.sum(axis=(1, 2))).max():g}/"
                  f"{np.abs(position.sum(axis=2)).max():g}")
    for index, (label, start, end) in enumerate(WINDOWS):
        report(daily, label, start, end, intervals=index < 3)
        clock_profile(auction_residual, intraday_residual, dates, start, end)


if __name__ == "__main__":
    main()
