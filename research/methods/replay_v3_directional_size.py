"""Replay one gate-confirmed directional size rule on unchanged native V3 ladder prices."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from paper_v3_allocation_curves import reclear
from replay_v3_allocation import LEDGER, read_live
from replay_v3_physical_ladders import V3_BUFFER, around_center, matched_captures
from v3_allocation_ladders import NATIVE, split_kw

FEEDBACK = (0.0, 0.0187, 0.0374)


def confirmed_direction(captured):
    """Return +1 for supported buy, −1 for supported sell, or zero for no agreement."""
    if (
        not {"trail", "trail_hours", "sp4"}.issubset(captured.columns)
        or not captured.trail_hours.eq(24).all()
        or captured.trail.nunique(dropna=False) != 1
    ):
        return np.zeros(len(captured))
    trail = captured.trail.iloc[0]
    direct = captured.sp4.to_numpy()
    if not np.isfinite(trail) or trail == 0:
        return np.zeros(len(captured))
    agree = np.isfinite(direct) & (np.sign(direct) == np.sign(trail))
    return np.where(agree, np.sign(trail), 0)


def size_books(native, direction):
    """Keep all native limits and return independent per-rung buy and sell MW arrays."""
    bid, ask, volume = native
    # 60 and 180 MW caps with ten equal rungs give whole kW at all factors.
    buy = volume * np.where(direction < 0, 0.5, 1.0)[:, None]
    sell = volume * np.where(direction > 0, 0.5, 1.0)[:, None]
    neutral = volume * np.where(direction == 0, 1.0, 0.75)[:, None]
    return {
        "V3_native": native,
        "directional": np.stack((bid, ask, buy, sell)),
        "neutral": np.stack((bid, ask, neutral)),
    }


def plan(directory, frame):
    """Build native prices once for each cap and put the size rule on the same prices."""
    hours = {}
    direction_rows = []
    for captured, center in matched_captures(directory, frame):
        direction = confirmed_direction(captured)
        books = {}
        for cap in (60, 180):
            native = around_center(center, V3_BUFFER + NATIVE, split_kw(cap, 10), -500.0, 1200.0)
            books[cap] = size_books(native, direction)
        hours.update({hour: (i, books) for i, hour in enumerate(captured.index)})
        direction_rows.extend(zip(captured.index, direction, strict=True))
    return hours, pd.Series(dict(direction_rows), name="direction")


def summarize(results):
    """Compare signed-feedback EUR, losses, and a native benchmark matched to filled MWh."""
    days = results[results.model.eq("official")].time.dt.normalize().value_counts()
    full = results.time.dt.normalize().isin(days[days.eq(24)].index)
    rows = []
    for (cap, scenario, shock), group in results[full & results.cap.gt(20)].groupby(
        ["cap", "scenario", "shock"]
    ):
        volume = group.groupby("model").mwh.sum()
        for beta in FEEDBACK:
            adjusted = group.pnl - beta * group.position * (group.position - group.actual_position)
            daily = adjusted.groupby([group.time.dt.normalize(), group.model]).sum().unstack()
            daily["matched_native"] = daily.V3_native * volume.directional / volume.V3_native
            for model, cash in daily.items():
                edge = cash - daily.V3_native
                equity = np.r_[0.0, cash.cumsum()]
                rows.append(
                    (
                        cap,
                        scenario,
                        shock,
                        beta,
                        model,
                        len(cash),
                        volume.get(model, volume.directional),
                        cash.sum(),
                        cash.min(),
                        (np.maximum.accumulate(equity) - equity).max(),
                        (cash < 0).sum(),
                        edge.sum() - edge.nlargest(2).sum(),
                    )
                )
    return pd.DataFrame(
        rows,
        columns=[
            "cap",
            "scenario",
            "quote_stress",
            "feedback",
            "model",
            "days",
            "mwh",
            "pnl",
            "worst",
            "drawdown",
            "loss_days",
            "lift_ex_top2",
        ],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=LEDGER)
    parser.add_argument("--centers", type=Path, required=True)
    parser.add_argument("--curves", type=Path, nargs="+", required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    frame, raw = read_live(args.ledger)
    orders, directions = plan(args.centers, frame)
    results = reclear(frame, raw, orders, args.curves, shocks=(0, 5))
    results["direction"] = results.time.map(directions)
    if args.output:
        results.to_parquet(args.output, index=False)
    print(
        "Matched directions by hour",
        directions.loc[results.time.unique()].value_counts().sort_index().to_dict(),
    )
    print(summarize(results).round(4).to_string(index=False))


if __name__ == "__main__":
    main()
