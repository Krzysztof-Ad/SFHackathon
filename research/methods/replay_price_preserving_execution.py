"""Replay two modest size changes on frozen native and capped 60 MW auction prices."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from score_wider_phase import (
    CURVES,
    LEDGER,
    arrays,
    fill_bounds,
    grade_day,
    ledger_round,
    normalize_prices,
    order_frame,
    remove_book,
)

START, HOLDOUT, END = "2025-07-31", "2025-09-10", "2025-09-25"
POLICIES = ("equal", "daylight_inward_half", "daylight_opposing_outer")


def volumes(native, hour, direction):
    """Return per-rung buy and sell sizes for the control and both preregistered policies."""
    inward = native.copy()
    buy, sell = native.copy(), native.copy()
    if 6 <= hour <= 17:
        inward[:5] += 0.5
        inward[5:] -= 0.5
        if direction > 0:
            sell[-4:] -= 1.5
        if direction < 0:
            buy[-4:] -= 1.5
    return {"equal": (native, native), "daylight_inward_half": (inward, inward),
            "daylight_opposing_outer": (buy, sell)}


def capped_prices(native, forecast, floor, ceiling):
    """Recreate the live untrailed V5 center translation capped at €5/MWh."""
    bids, asks = native[:2]
    center = (bids[:, 0] + asks[:, 0]) / 2
    target = forecast.da + (forecast.physical_spread / 0.45).clip(-35, 35)
    if not np.isfinite(target).all():
        raise ValueError("Missing V5 untrailed center")
    move = np.round(np.clip(target.to_numpy() - center, -5, 5), 4)
    move[(bids.min(axis=1) + move < floor) | (asks.max(axis=1) + move > ceiling)] = 0
    return np.round(native[:2] + move[None, :, None], 4)


def paired_day(day, ledger, papers, curves, forecasts):
    """Verify one gate and reclear all price bases and sizes on its genuinely released curves."""
    paper = json.loads((papers / f"ladders-{day}.json").read_text())
    proof = json.loads((forecasts / f"{day}.json").read_text())
    data_path = forecasts / f"forecast-{day}.parquet"
    if (
        any(str(paper[key]) != str(proof[key]) for key in ("game_id", "round_id"))
        or pd.Timestamp(paper["gate"]) != pd.Timestamp(proof["gate"])
        or pd.Timestamp(paper["logged_deadline"]) != pd.Timestamp(proof["deadline"])
        or pd.Timestamp(proof["server_after_book"]) >= pd.Timestamp(proof["deadline"])
        or hashlib.sha256(data_path.read_bytes()).hexdigest() != proof["forecast_sha256"]
    ):
        raise ValueError("V5 forecast gate, deadline or SHA-256 proof differs")
    rid, raw, acceptance, result = ledger_round(ledger, paper["game_id"], day)
    if (
        rid != paper["round_id"]
        or hashlib.sha256(raw.encode()).hexdigest() != paper["incumbent_acceptance"]["book_sha256"]
    ):
        raise ValueError("Accepted book identity differs")
    payload, receipt, official = map(json.loads, (raw, acceptance, result))
    curve = pd.read_parquet(next(curves.glob(f"curves-{day}-*.parquet")))
    if grade_day(paper, payload, receipt, official, curve) is None:
        raise ValueError("Official outcomes are incomplete")
    hours = pd.DatetimeIndex(pd.to_datetime(paper["delivery"], utc=True))
    forward = pd.read_parquet(data_path)
    if not hours.equals(forward.index):
        raise ValueError("V5 forecast does not contain the same UTC products")
    caps = paper["order_constraints"]
    floor, ceiling = caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"]
    native = np.asarray(next(b for cap, b in paper["books"].items() if float(cap) == 60)["V3_native"])
    capped = capped_prices(native, forward, floor, ceiling)
    filled = order_frame(official["orders"])
    accepted = order_frame(payload["orders"])
    rows = []
    for i, hour in enumerate(hours):
        own = filled[filled.delivery_utc.eq(hour)]
        official_pos = own.energy_mwh.sum()
        settlement = own.realised_price_eur_mwh.iloc[0]
        original = normalize_prices(*curve.loc[curve.delivery_utc.eq(hour), CURVES].to_numpy().T)
        residual = remove_book(original, arrays(accepted[accepted.delivery_utc.eq(hour)]))
        direction = paper["size_rule_direction"][i]
        for center, prices in (("V3", native[:2]), ("cap5", capped)):
            for policy, (buy, sell) in volumes(native[2, i], hour.hour, direction).items():
                for away in (0, 5):
                    bid = np.maximum(prices[0, i] - away, floor).round(4)
                    ask = np.minimum(prices[1, i] + away, ceiling).round(4)
                    price, (b0, b1), (s0, s1) = fill_bounds(residual, (bid, ask, buy, sell))
                    span = settlement - price
                    signed = b0 - s0
                    cash = signed * span
                    low, high = sorted(((b0 - s1) * span, (b1 - s0) * span))
                    adverse = b0 if span < 0 else (s0 if span > 0 else 0.0)
                    rows.append((day, hour, center, policy, away, cash, low, high, b0+s0,
                                 adverse, signed, official_pos))
    return rows


def blocked_interval(edges):
    """Return a 90% circular three-day block bootstrap interval for paired EUR in the window."""
    if len(edges) < 3:
        return (np.nan, np.nan)
    rng = np.random.default_rng(514)
    n = len(edges)
    starts = rng.integers(n, size=(10_000, (n + 2) // 3))
    picks = ((starts[:, :, None] + np.arange(3)) % n).reshape(10_000, -1)[:, :n]
    return np.quantile(np.asarray(edges)[picks].sum(axis=1), [0.05, 0.95])


def summary(frame):
    """Report fixed-settlement and adverse/feedback paired economics on separate date windows."""
    rows = []
    dates = frame.day
    for window, subset in (("development", frame[dates < HOLDOUT]), ("holdout", frame[dates >= HOLDOUT])):
        for center, group in subset.groupby("center"):
            for scenario, away, fee, feedback in (("gross", 0, 0, 0), ("fee5", 0, 5, 0),
                    ("outward5_fee5", 5, 5, 0), ("feedback06", 0, 0, .06)):
                selected = group[group.away.eq(away)].copy()
                selected["pnl"] = selected.cash - fee * selected.mwh - feedback * selected.position * (
                    selected.position - selected.official_pos
                )
                daily = selected.pivot_table(index="day", columns="policy", values="pnl", aggfunc="sum")
                volume = selected.groupby("policy")[["mwh", "adverse_mwh"]].sum()
                for policy in POLICIES[1:]:
                    cash = daily[policy]
                    edge = cash - daily.equal
                    lo, hi = blocked_interval(edge)
                    equity = np.r_[0.0, cash.cumsum()]
                    base_equity = np.r_[0.0, daily.equal.cumsum()]
                    rows.append({
                        "window": window, "center": center, "scenario": scenario, "policy": policy,
                        "n": len(edge), "base": daily.equal.sum(), "edge": edge.sum(),
                        "drop2": edge.sum() - edge.nlargest(2).sum(), "wins": edge.gt(0.01).sum(),
                        "base_worst": daily.equal.min(), "worst": cash.min(),
                        "dd_delta": (np.maximum.accumulate(equity)-equity).max()
                                    - (np.maximum.accumulate(base_equity)-base_equity).max(),
                        "volume_delta": volume.loc[policy, "mwh"] - volume.loc["equal", "mwh"],
                        "adverse_mwh_delta": volume.loc[policy, "adverse_mwh"] - volume.loc["equal", "adverse_mwh"],
                        "block_p05": lo, "block_p95": hi,
                    })
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=LEDGER)
    parser.add_argument("--papers", type=Path, required=True)
    parser.add_argument("--curves", type=Path, required=True)
    parser.add_argument("--forecasts", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for day in pd.date_range(START, END).strftime("%Y-%m-%d"):
        try:
            rows.extend(paired_day(day, args.ledger, args.papers, args.curves, args.forecasts))
        except (OSError, ValueError, KeyError, StopIteration, TypeError) as error:
            print(f"Excluded {day}: {type(error).__name__} {error}", flush=True)
    frame = pd.DataFrame(rows, columns=[
        "day", "time", "center", "policy", "away", "cash", "cash_low", "cash_high", "mwh",
        "adverse_mwh", "position", "official_pos",
    ])
    frame.to_parquet(args.output, index=False)
    print(summary(frame).round(2).to_string(index=False))


if __name__ == "__main__":
    main()
