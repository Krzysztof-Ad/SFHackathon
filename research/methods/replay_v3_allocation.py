"""Offline, gate-timed auction quote study using archived and actual pinned V3 books."""

import argparse
import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

LEDGER = Path.home() / ".local/state/sfhackathon/live/ledger.sqlite3"
OFFSETS = np.array([0, -5, 5, -10, 10, -15, 15])


def read_history(path):
    """Load gate-time V3 quotes and released EUR/MWh marks from an hourly replay CSV."""
    frame = pd.read_csv(path)
    frame.index = pd.to_datetime(frame.pop("delivery_utc"), utc=True)
    return frame.sort_index().dropna(subset=["clearing", "spread"])


def books(db):
    """Extract original 20 MW books and any released fills from a read-only ledger."""
    rows = []
    records = db.execute("""
        SELECT rounds.round_id,payload,results.data,results.complete,evidence FROM rounds
        LEFT JOIN results USING (round_id)
        WHERE state='accepted' AND substr(json_extract(payload, '$.orders[0].delivery_utc'),1,10)>='2025-03-11'
        ORDER BY substr(json_extract(payload, '$.orders[0].delivery_utc'),1,10)
    """)
    for round_id, payload, result, complete, evidence in records:
        orders = json.loads(payload)["orders"]
        # These are release f0b3bba's original uncrossed one-row books. Bounded trials used 1 MW.
        if len(orders) != 48 or {r["volume_mw"] for r in orders} != {20.0}:
            continue
        marks = (json.loads(result) if result else {}) or {}
        if marks.get("voided_by"):
            continue
        actual = {(pd.Timestamp(o["delivery_utc"]), o["side"]): o for o in marks.get("orders", [])}
        for order in orders:
            ts = pd.Timestamp(order["delivery_utc"])
            side = order["side"]
            mark = actual.get((ts, side), {})
            rows.append(
                {
                    "time": ts,
                    "side": side,
                    "limit": order["price_eur_mwh"],
                    "round_id": round_id,
                    "complete": bool(complete),
                    "filled": mark.get("filled_mw"),
                    "cash": mark.get("pnl_eur"),
                    "clearing": mark.get("day_ahead_price_eur_mwh"),
                    "settlement": mark.get("realised_price_eur_mwh"),
                    "released": mark.get("pnl_available", False),
                    "accepted_at": (json.loads(evidence) or {}).get("accepted_at") if evidence else None,
                }
            )
    records = pd.DataFrame(rows)
    return records


def read_live(ledger):
    """Return accepted one-row V3 limits and corresponding official marks, indexed by UTC hour."""
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.execute("BEGIN")
        records = books(db)
    wide = records.pivot(index="time", columns="side", values="limit").rename(
        columns={"buy": "v3_buy", "sell": "v3_sell"}
    )
    marks = records[records.side == "buy"].set_index("time")[
        ["clearing", "settlement", "round_id", "complete", "released", "accepted_at"]
    ]
    marks["spread"] = marks.pop("settlement") - marks["clearing"]
    return wide.join(marks), records


def context(frame):
    """Map each UTC hour to its six-hour block and its V3 fair-price half for the day."""
    fair = frame[["v3_buy", "v3_sell"]].mean(axis=1)
    rank = fair.groupby(fair.index.normalize()).rank(pct=True)
    block = frame.index.hour // 6
    return block, (rank >= 0.5).to_numpy()


def paper_cash(order, clearing, spread, shock):
    """Return fixed-price EUR cash and filled MWh with an adverse entry shock."""
    bid, ask, buy, sell = order
    buy = buy * (bid > clearing + shock)
    sell = sell * (ask < clearing - shock)
    return (buy - sell) * spread - (buy + sell) * shock, buy + sell


def policies(frame, window):
    """Return alternative one-row books, using at most `window` gate-eligible days."""
    bid, ask, clearing, spread = frame[["v3_buy", "v3_sell", "clearing", "spread"]].to_numpy().T
    block, high = context(frame)
    time = frame.index
    fair = (bid + ask) / 2
    target = time.normalize()
    spread = np.clip(spread, -100, 100)
    base = np.column_stack([bid, ask, np.full(len(bid), 20), np.full(len(bid), 20)])
    result = {
        name: base.copy()
        for name in ("V3_20", "mean20", "conditional20", "sizing20", "median20", "slope20")
    }
    # Estimate incremental side cash on the paired residual sample. Averaging gross with
    # adverse €5 uses both near-touch and wider executions. Spread is clipped only for learning.
    bc = np.mean(
        [(bid[:, None] + OFFSETS > clearing[:, None] + s) * (spread[:, None] - s) for s in (0, 5)],
        axis=0,
    )
    sc = np.mean(
        [(ask[:, None] + OFFSETS < clearing[:, None] - s) * (-spread[:, None] - s) for s in (0, 5)],
        axis=0,
    )
    combos = np.array(
        [(b, z) for b, x in enumerate(OFFSETS) for z, y in enumerate(OFFSETS) if x - y < 9]
    )
    penalty = 0.06 * np.abs(OFFSETS)
    for day in target.unique():
        gate = day - pd.Timedelta(hours=12)
        avail = (
            (time < gate)
            & (time >= gate - pd.Timedelta(days=window))
            & np.isfinite(clearing)
            & np.isfinite(spread)
        )
        if avail.sum() < 168:
            continue
        idx = np.flatnonzero(target == day)
        residual = clearing[avail] - fair[avail]
        group_spread = spread[avail]
        ga, gs = bc[avail], sc[avail]
        g_buy, g_sell = ga.mean(axis=0), gs.mean(axis=0)
        err = clearing[avail] + spread[avail] - fair[avail]
        result["median20"][idx, :2] += np.clip(np.median(err) / 2, -15, 15)
        for mode in ("mean20", "conditional20", "sizing20", "slope20"):
            for h, rank in set(zip(block[idx], high[idx])):
                j = idx[(block[idx] == h) & (high[idx] == rank)]
                group = (block[avail] == h) & (high[avail] == rank)
                broad = block[avail] == h
                if mode == "slope20":
                    weights = 0.20 + 0.45 * broad + group
                    core = np.abs(residual) < 30
                    if core.sum() < 48:
                        continue
                    x = residual[core]
                    y = group_spread[core]
                    w = weights[core]
                    xm, ym = np.average(x, weights=w), np.average(y, weights=w)
                    slope = np.average((x - xm) * (y - ym), weights=w) / (
                        10 + np.average((x - xm) ** 2, weights=w)
                    )
                    slope = min(slope, -0.25)
                    shift = np.clip(0.5 * (xm - ym / slope), -15, 15)
                    result[mode][j, :2] += shift
                    continue
                if mode == "mean20":
                    buy, sell = g_buy, g_sell
                else:
                    # A 6-hour block shares its observations across high/low forecast-price groups.
                    weights = 0.20 + 0.45 * broad + group
                    buy = np.average(ga, axis=0, weights=weights)
                    sell = np.average(gs, axis=0, weights=weights)
                if mode == "sizing20":
                    for side, payoff, raw in ((0, buy, ga), (1, sell, gs)):
                        # Change size only when the conditional gross/€5 value is clearly negative.
                        n_days = max(1, avail.sum() / 24)
                        downside = raw[:, 0].std() / np.sqrt(n_days * 6)
                        if payoff[0] + downside < 0:
                            result[mode][j, side + 2] = 10
                    continue
                u, v = combos.T
                joint = buy[u] + sell[v] - penalty[u] - penalty[v]
                chosen = combos[joint.argmax()]
                result[mode][j, :2] += OFFSETS[chosen]
    for matrix in result.values():
        matrix[:, :2] = matrix[:, :2].clip(-500, 1200).round(4)
    return result


def summary(time, pnl, mwh, base):
    """Summarize hourly paired EUR cash, filled energy and daily drawdown."""
    daily = pd.DataFrame({"pnl": pnl, "diff": pnl - base}, index=time).groupby(time.normalize()).sum()
    equity = np.r_[0, daily.pnl.cumsum()]
    return (
        len(daily),
        pnl.sum(),
        (pnl - base).sum(),
        daily.pnl.min(),
        (np.maximum.accumulate(equity) - equity).max(),
        mwh.sum(),
        (daily.pnl > 0).sum(),
        (daily["diff"] > 1e-5).sum(),
        (daily["diff"] < -1e-5).sum(),
    )


def report(frame, res, periods):
    """Print fixed-tape one-row cash and downside for half-open UTC date ranges."""
    index = frame.index
    t = frame[["clearing", "spread"]].to_numpy().T
    for begin, end in periods:
        m = (
            (index >= pd.Timestamp(begin, tz="UTC"))
            & (index < pd.Timestamp(end, tz="UTC"))
            & np.isfinite(t[1])
        )
        rows = []
        for shock in (0, 5, 15):
            base, _ = paper_cash(res["V3_20"].T, *t, shock)
            for name, orders in res.items():
                pnl, mwh = paper_cash(orders.T, *t, shock)
                rows.append((name, shock, *summary(index[m], pnl[m], mwh[m], base[m])))
        print(f"{begin} to {end} exclusive, {m.sum()} hours")
        print(
            pd.DataFrame(
                rows,
                columns=[
                    "policy",
                    "shock",
                    "days",
                    "pnl",
                    "delta",
                    "worst",
                    "mdd",
                    "mwh",
                    "pos_days",
                    "beats",
                    "loses",
                ],
            )
            .round(2)
            .to_string(index=False)
        )


ARCHIVE_PERIODS = [
    ("2024-02-01", "2024-07-01"),
    ("2024-07-01", "2024-10-01"),
    ("2024-10-01", "2025-01-01"),
]
LIVE_PERIODS = [("2025-04-01", "2025-05-01"), ("2025-05-02", "2025-05-09")]


def input_options(parser):
    """Add mutually exclusive historical CSV and read-only SQLite sources."""
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--historical-quotes", type=Path)
    source.add_argument("--ledger", type=Path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    input_options(parser)
    args = parser.parse_args()
    if args.ledger:
        frame, _ = read_live(args.ledger)
        periods = LIVE_PERIODS
    else:
        frame = read_history(args.historical_quotes)
        periods = ARCHIVE_PERIODS
    for days in (14, 28, 56):
        print(f"Lookback {days} days")
        report(frame, policies(frame, days), periods)


if __name__ == "__main__":
    main()
