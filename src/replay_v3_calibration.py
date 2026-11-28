"""Compare the pinned single-row V3 book with a gate-time median bias correction offline."""

import argparse
import json
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd


def settled_v3(ledger: Path, start: str, end: str) -> pd.DataFrame:
    """Read finalized 20 MW books from a known V3 deployment interval, inclusive."""
    orders = []
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        records = db.execute("""
            SELECT data FROM results JOIN rounds USING (round_id)
            WHERE complete = 1 AND state = 'accepted'
              AND substr(json_extract(payload, '$.orders[0].delivery_utc'), 1, 10) BETWEEN ? AND ?
        """, (start, end))
        for (raw,) in records:
            result = json.loads(raw)
            if result.get("voided_by") or not result["score"]["pnl_complete"]:
                continue
            book = result["orders"]
            if len(book) != 48 or any(o["volume_mw"] != 20 or not o["pnl_available"] for o in book):
                raise ValueError("Expected a settled single-row V3 book at 20 MW per side")
            orders.extend(book)
    if not orders:
        raise ValueError("No settled books in the selected deployment interval")
    frame = pd.DataFrame(orders)
    frame["delivery_utc"] = pd.to_datetime(frame.delivery_utc, utc=True)
    quotes = frame.pivot(index="delivery_utc", columns="side", values="price_eur_mwh")
    marks = frame.loc[frame.side == "buy"].set_index("delivery_utc")
    quotes = quotes.rename(columns={"buy": "v3_buy", "sell": "v3_sell"})
    return quotes.assign(clearing=marks.day_ahead_price_eur_mwh,
                         spread=marks.realised_price_eur_mwh - marks.day_ahead_price_eur_mwh)


def midpoint_shift(hours: pd.DataFrame) -> pd.Series:
    """Return the EUR/MWh correction from released original-book errors for each delivery hour."""
    residual = hours.clearing + hours.spread - (hours.v3_buy + hours.v3_sell) / 2
    days = hours.index.normalize()
    corrections = {}
    for day in days.unique():
        gate = day - pd.Timedelta(hours=12)
        recent = residual.loc[(residual.index >= gate - pd.Timedelta(days=7)) & (residual.index < gate)].dropna()
        corrections[day] = np.clip(recent.median() / 2, -15., 15.) if len(recent) >= 24 else 0.
    return pd.Series(days.map(corrections), index=hours.index)


def compare(hours: pd.DataFrame, score_from: str) -> pd.DataFrame:
    """Compare strict 1 MW fills at fixed settlement, with 0, 5 or 15 EUR/MWh adverse entry."""
    if hours.index.has_duplicates or not hours.index.is_monotonic_increasing:
        raise ValueError("Expected unique hourly UTC rows in chronological order")
    cols = ["v3_buy", "v3_sell", "clearing", "spread"]
    if not np.isfinite(hours[cols]).all().all() or (hours.v3_buy >= hours.v3_sell).any():
        raise ValueError("Expected finite released marks and an uncrossed V3 book")
    shift = midpoint_shift(hours)
    scored = hours.loc[score_from:]
    if scored.empty:
        raise ValueError("No scored hours on or after the supplied date")
    summary = []
    for policy, offset in (("V3", 0.), ("recentered", shift.reindex(scored.index))):
        bid = (scored.v3_buy + offset).clip(-500, 1200).round(4)
        ask = (scored.v3_sell + offset).clip(-500, 1200).round(4)
        for shock in (0, 5, 15):
            position = (bid > scored.clearing + shock).astype(int) - (ask < scored.clearing - shock).astype(int)
            pnl = position * scored.spread - position.abs() * shock
            days = pnl.groupby(pnl.index.normalize()).sum()
            equity = np.r_[0., days.cumsum()]
            summary.append(dict(policy=policy, adverse=shock, days=len(days), hours=len(pnl),
                                pnl=days.sum(), worst_day=days.min(), drawdown=max(np.maximum.accumulate(equity)-equity),
                                mwh=position.abs().sum(), winning_days=(days > 0).sum()))
    return pd.DataFrame(summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--ledger", type=Path, help="Read-only ledger from the pinned V3 run")
    source.add_argument("--hourly", type=Path, help="CSV from replay_model_combination.py --hourly")
    parser.add_argument("--start", required=True, help="First input day, including warm-up")
    parser.add_argument("--end", required=True, help="Last released input day, inclusive")
    parser.add_argument("--score-from", help="First day included in P&L after warm-up")
    args = parser.parse_args()
    if args.ledger:
        frame = settled_v3(args.ledger, args.start, args.end)
    else:
        frame = pd.read_csv(args.hourly)
        frame.index = pd.to_datetime(frame.pop("delivery_utc"), utc=True)
    frame = frame.sort_index().loc[args.start:args.end]
    print(compare(frame, args.score_from or args.start).round(2).to_string(index=False))


if __name__ == "__main__":
    main()
