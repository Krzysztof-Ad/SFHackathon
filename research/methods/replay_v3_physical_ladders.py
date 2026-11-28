"""Cross verified predeadline V3 and physical fair values with native and slope ladders."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from paper_v3_allocation_curves import reclear, report
from replay_archive_thermal_switch import THRESHOLD
from replay_v3_allocation import LEDGER, read_live
from v3_allocation_ladders import NATIVE, gate_slope, live_outlook, split_kw

V3_BUFFER = 4.5


def verified_capture(path):
    """Read the captured price inputs only when the server receipt and SHA-256 agree."""
    receipt = json.loads(path.with_suffix(".json").read_text())
    if not receipt.get("phys_sha256"):
        return None, receipt
    if pd.Timestamp(receipt["server_after_book"]) >= pd.Timestamp(receipt["deadline"]):
        raise ValueError(f"Archived center was captured after deadline in {path}")
    if hashlib.sha256(path.read_bytes()).hexdigest() != receipt["price_sha256"]:
        raise ValueError(f"Archived prices do not match the receipt in {path}")
    captured = pd.read_parquet(path).sort_index()
    stamp = pd.Timestamp(receipt["delivery_day"], tz="UTC")
    if pd.Timestamp(receipt["gate"]) != stamp - pd.Timedelta(hours=12):
        raise ValueError(f"Archived physical gate does not match the delivery day in {path}")
    if not captured.index.equals(pd.date_range(stamp, periods=24, freq="h")):
        raise ValueError(f"Archived price products do not match the receipt in {path}")
    return captured, receipt


def physical_center(captured):
    """Return the two-stage thermal paper fair in EUR/MWh before either ladder is applied."""
    center = captured.da + (2 * captured.sp2).clip(-35, 35)
    if not np.isfinite(center).all():
        raise ValueError("Archived physical center is missing")
    return center


def around_center(center, margin, volume, floor, ceiling):
    """Return rounded bid/ask arrays and matching per-rung MW for the UTC delivery products."""
    fair = np.asarray(center)[:, None]
    bids = (fair - margin).clip(floor, ceiling).round(4)
    asks = (fair + margin).clip(floor, ceiling).round(4)
    return np.stack((bids, asks, np.broadcast_to(volume, bids.shape)))


def cross_books(v3, physical, slope, cap, rows=10, floor=-500.0, ceiling=1200.0):
    """Return the four center/width books with equal per-side sizes and prices in EUR/MWh."""
    offset = 30.5 * np.linspace(0.0, 1.0, rows) ** 1.35
    volume = split_kw(cap, rows)
    widths = {"native": 1.0, "slope": np.clip(slope / 0.0085, 0.60, 1.45)[:, None]}
    return {
        f"{name}_{width}": around_center(center, V3_BUFFER + multiplier * offset, volume, floor, ceiling)
        for name, center in (("V3", v3), ("physical", physical))
        for width, multiplier in widths.items()
    }


def trailed_books(v3, captured, cap):
    """Put V3, trailed thermal, hard switch, and smooth centers on one identical native ladder."""
    if (
        not captured.trail_hours.eq(24).all()
        or captured.trail.nunique(dropna=False) != 1
        or not np.isfinite(captured.trail).all()
    ):
        raise ValueError("Trailed switch requires a shared 24-hour gate signal")
    trail = abs(captured.trail.iloc[0])
    thermal = captured.da + (2 * captured.spmix).clip(-35, 35)
    if not np.isfinite(thermal).all():
        raise ValueError("Archived thermal center is missing")
    weight = trail / (trail + round(THRESHOLD, 5))
    centers = {
        "V3_native": v3,
        "thermal_native": thermal,
        "switch_native": thermal if trail > THRESHOLD else v3,
        "smooth_native": v3 + weight * (thermal - v3),
    }
    margin = V3_BUFFER + NATIVE
    volume = split_kw(cap, 10)
    return {
        name: around_center(center, margin, volume, -500.0, 1200.0) for name, center in centers.items()
    }


def daylight_books(v3, physical, slope, hours, cap, rows=10, floor=-500.0, ceiling=1200.0):
    """Cross midpoint and slope during UTC products 06–17, retaining native V3 overnight."""
    daylight = (hours.hour >= 6) & (hours.hour <= 17)
    midpoint = np.where(daylight, (np.asarray(v3) + np.asarray(physical)) / 2, v3)
    multiplier = np.where(daylight, np.clip(slope / 0.0085, 0.60, 1.45), 1.0)[:, None]
    offset = 30.5 * np.linspace(0.0, 1.0, rows) ** 1.35
    volume = split_kw(cap, rows)
    return {
        f"{name}_{style}": around_center(center, V3_BUFFER + width * offset, volume, floor, ceiling)
        for name, center in (("V3", v3), ("midpoint", midpoint))
        for style, width in (("native", 1.0), ("day_slope", multiplier))
    }


def matched_captures(directory, frame):
    """Yield gate captures alongside the same round's fully settled native V3 center."""
    for path in sorted(directory.glob("forward-*.parquet")):
        if not path.with_suffix(".json").exists():
            continue
        captured, receipt = verified_capture(path)
        if captured is None or not captured.index.isin(frame.index).all():
            continue
        target = frame.reindex(captured.index)
        if len(target) != 24 or not target["complete"].eq(True).all() or target.spread.isna().any():
            continue
        if (
            not target.round_id.eq(receipt["round_id"]).all()
            or not (target.v3_sell - target.v3_buy).between(8.999, 9.001).all()
        ):
            continue
        v3 = (target.v3_buy + target.v3_sell) / 2
        yield captured, v3


def matched_centers(directory, frame, outlook, trailed_switch=False, daylight_midpoint=False):
    """Build wider candidates from matched predeadline and settled inputs."""
    plan = {}
    for captured, v3 in matched_captures(directory, frame):
        if trailed_switch:
            books = {cap: trailed_books(v3, captured, cap) for cap in (60, 180)}
        else:
            physical = physical_center(captured)
            slope = gate_slope(outlook.reindex(captured.index))
            if daylight_midpoint:
                books = {
                    cap: daylight_books(v3, physical, slope, captured.index, cap) for cap in (60, 180)
                }
            else:
                books = {cap: cross_books(v3, physical, slope, cap) for cap in (60, 180)}
        for i, hour in enumerate(captured.index):
            plan[hour] = (i, books)
    return plan


def concentration(results):
    """Report paired daily deltas and dependence on the top two gain days."""
    hours = results.loc[results.model == "official"].groupby(results.time.dt.normalize()).size()
    fit = results[results.time.dt.normalize().map(hours).eq(24) & (results.cap > 20)].copy()
    fit["day"] = fit.time.dt.normalize()
    daily = fit.groupby(["cap", "scenario", "shock", "day", "model"]).pnl.sum().unstack("model")
    delta = daily.drop(columns="V3_native").subtract(daily.V3_native, axis=0)
    summary = []
    for (cap, scenario, shock), group in delta.groupby(level=["cap", "scenario", "shock"]):
        for model in group:
            values = group[model]
            best_two = values.nlargest(2).sum()
            summary.append(
                (
                    cap,
                    scenario,
                    shock,
                    model,
                    values.sum(),
                    best_two,
                    values.sum() - best_two,
                    values.min(),
                    int((values > 0).sum()),
                )
            )
    print(
        pd.DataFrame(
            summary,
            columns=[
                "cap",
                "scenario",
                "shock",
                "model",
                "delta_eur",
                "best_two_days",
                "without_best_two",
                "worst_delta",
                "days_ahead",
            ],
        )
        .round(2)
        .to_string(index=False)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=LEDGER)
    parser.add_argument(
        "--centers", type=Path, required=True, help="Predeadline thermal gate Parquets and receipts"
    )
    parser.add_argument("--curves", type=Path, nargs="+", required=True)
    parser.add_argument("--output", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--trailed-switch",
        action="store_true",
        help="Compare four trailed switch and blend policies using identical native ladders",
    )
    modes.add_argument(
        "--daylight-midpoint",
        action="store_true",
        help="Cross daylight midpoint pricing and slope widths, with native V3 outside 06–17 UTC",
    )
    args = parser.parse_args()
    frame, raw = read_live(args.ledger)
    outlook = None if args.trailed_switch else live_outlook(args.ledger)
    plan = matched_centers(args.centers, frame, outlook, args.trailed_switch, args.daylight_midpoint)
    results = reclear(frame, raw, plan, args.curves, shocks=(0, 5, 15))
    if args.output:
        results.to_parquet(args.output, index=False)
    report(results)
    concentration(results)


if __name__ == "__main__":
    main()
