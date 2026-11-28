"""Replay equal-weight V3/V4 limit prices on single-row, 1 MW books.

Example: uv run python research/methods/replay_model_combination.py 2024-01-01 2024-12-31
For live dates add --ledger PATH. Supply --v3-shadows DIR for pre-clearing JSON
captures with book.day, book.buy and book.sell arrays in UTC hourly order.
On trial dates with a capture, use its V3 limits and the submitted V4 limits.
Other books reconstruct daily model and commodity vintages from the latest ledger.
The optional --hourly CSV preserves every quoted limit and the input provenance.
For a paper book, use one date twice and add --ledger PATH --paper --hourly NEW.csv.
The local snapshot must contain 24 unpriced outlook and revision rows for that day.
2024 freezes both fits at the first gate in each half-year. Live replay refits
V3 daily and V4 every third day, with the prior round's available labels.
The V3 input has D-1 clearing and realised values through D-2 noon. The V4
input uses D-1 clearing and realised values through D-1 noon. A ledger with
no early live forecast revisions uses missing features for those hours. The
price-taking fill rule excludes equality. Moving entry by €5 changes both
execution eligibility and P&L; actual price and settlement impact are unknown.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import types

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
V3 = "f0b3bba366e74a8fed5c0f0d91f2ba6b3863e7ff"
V4 = "ebce618b5ac127952044df3acb2fe3ba6618a8c2"
ORIGIN = pd.Timestamp("2025-02-13", tz="UTC")
CAPS = dict(price_floor_eur_mwh=-500, price_cap_eur_mwh=1200,
            max_buy_mw_per_product=1, max_sell_mw_per_product=1,
            max_orders_per_side_per_product=1)


def strategy_at(ref):
    """Load the strategy source at a locally available Git revision."""
    code = subprocess.check_output(["git", "-C", str(ROOT), "show", f"{ref}:src/strategy.py"])
    module = types.ModuleType(f"strategy_{ref}")
    sys.modules[module.__name__] = module
    exec(compile(code, f"{ref}:src/strategy.py", "exec"), module.__dict__)
    return module


def load_inputs(strategy, archive, ledger, paper_day=None):
    """Read the archive and optional ledger, returning hourly data and trial books."""
    frame = strategy.indexed(pd.read_parquet(archive / "prices_hourly"))
    commodities = strategy.load_commodities(archive)
    cache = archive / "revisions_hourly_v3.parquet"
    revisions = (pd.read_parquet(cache) if cache.exists() else
                 strategy.compute_revisions_from_rows(pd.read_parquet(archive / "forecasts")))
    trial_books = {}
    snapshot_time = None
    if ledger is not None:
        with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
            db.execute("BEGIN")
            snapshot_time = datetime.now(timezone.utc).isoformat()
            if paper_day is not None:
                raw = db.execute("""
                    SELECT delivery_utc, outlook_json, day_ahead, settlement FROM live_market
                    WHERE delivery_day=? AND voided_by IS NULL ORDER BY delivery_utc
                """, (str(paper_day.date()),)).fetchall()
                if len(raw) != 24 or any(da is not None or st is not None for _,_,da,st in raw):
                    raise ValueError("Paper capture requires 24 cached outlooks with unpublished DA and settlement")
                inputs = strategy.indexed(pd.DataFrame([
                    dict(json.loads(outlook), delivery_utc=stamp)
                    for stamp, outlook, _, _ in raw
                ]))
                frame = pd.concat([frame, inputs])
            rows = db.execute("""
                SELECT delivery_utc, outlook_json, day_ahead, settlement, realised_available,
                       demand_mw, wind_mw, solar_mw, thermal_available_mw
                FROM live_market WHERE voided_by IS NULL AND day_ahead IS NOT NULL
            """)
            live = []
            physical = ("demand_mw", "wind_mw", "solar_mw", "thermal_available_mw")
            for stamp, outlook, clearing, settlement, released, *actual in rows:
                live.append(dict(json.loads(outlook), delivery_utc=stamp, **{
                    strategy.CLEAR: clearing, strategy.SETTLE: settlement if released else np.nan,
                    **dict(zip(physical, actual if released else [np.nan] * len(physical))),
                }))
            if live:
                frame = pd.concat([frame, strategy.indexed(pd.DataFrame(live))])
                frame = frame[~frame.index.duplicated(keep="last")].sort_index()
            quotes = pd.read_sql_query("SELECT delivery_date,commodity,price,trade_date FROM live_commodities", db)
            if not quotes.empty:
                quotes["delivery_date"] = pd.to_datetime(quotes.delivery_date, utc=True)
                eligible = pd.to_datetime(quotes.trade_date, utc=True) <= quotes.delivery_date - pd.Timedelta(hours=12)
                quotes = quotes[eligible].pivot(index="delivery_date", columns="commodity", values="price")
                commodities = quotes.combine_first(commodities)
            rows = db.execute("SELECT delivery_utc, rev_json FROM live_revisions")
            updates = [dict(json.loads(row), delivery_utc=stamp) for stamp, row in rows]
            if updates:
                revisions = pd.concat([revisions, strategy.indexed(pd.DataFrame(updates))])
            if paper_day is not None:
                check = revisions.loc[~revisions.index.duplicated(keep="last")].reindex(inputs.index)
                if not check.notna().any(axis=1).all():
                    raise ValueError("Paper capture requires one cached forecast revision row per hour")
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='trial_rounds'").fetchone():
                for payload, in db.execute("""
                    SELECT r.payload FROM rounds r JOIN trial_rounds t USING(round_id)
                    WHERE r.state='accepted'
                """):
                    orders = json.loads(payload)["orders"]
                    if orders:
                        trial_books[orders[0]["delivery_utc"][:10]] = sorted(orders, key=lambda o:o["delivery_utc"])
    return strategy.attach_revisions(strategy.attach_commodities(frame, commodities), revisions), trial_books, snapshot_time


def combine_limits(frame):
    """Average each side's limits and flag opposite executable sides at the mean predicted DA."""
    for side in ("buy", "sell"):
        frame["blend_" + side] = ((frame["v3_" + side] + frame["v4_" + side]) / 2).round(4)
    mark = (frame.da3 + frame.da4) / 2
    def position(model):
        return (frame[model+"_buy"] > mark).astype(int) - (frame[model+"_sell"] < mark).astype(int)
    frame["opposite"] = position("v3") * position("v4") < 0
    return frame


def evaluate(v3, v4, history, trial_books, days, shadow_dir, paper=False):
    """Build books with their respective release and refit schedules, preserving partial archive days."""
    blocks = []
    fit_keys = [None, None]
    fits = [None, None]
    actuals = [v3.SETTLE, "demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"]
    for day in days:
        gate = day - pd.Timedelta(hours=12)
        prior = gate - pd.Timedelta(days=1)
        target = history.loc[(history.index >= day) & (history.index < day + pd.Timedelta(days=1))]
        complete = target[[v3.CLEAR,v3.SETTLE]].notna().all(axis=1)
        if not paper and (not complete.any() or (day.year >= 2025 and complete.sum() != 24)):
            continue
        if day.year < 2025:
            half = day.replace(month=1 if day.month < 7 else 7, day=1)
            cutoffs = [half - pd.Timedelta(hours=12)] * 2
        else:
            cutoffs = [prior, prior - pd.Timedelta(days=(day-ORIGIN).days % 3)]
        for i, (model, cutoff) in enumerate(zip((v3, v4), cutoffs)):
            if cutoff != fit_keys[i]:
                fits[i] = model.fit_settlement(history.loc[history.index < cutoff])
                fit_keys[i] = cutoff
        fresh = history.loc[history.index < day].tail(45*24).copy()
        fresh.loc[fresh.index >= gate, actuals] = np.nan
        # Pinned V3 prepared its book before refreshing realised data. The previous
        # auction already supplied D-1 DA anchors; this reproduces archived V3 midpoints.
        stale = fresh.tail(21*24).copy()
        stale.loc[stale.index >= prior, actuals] = np.nan
        da3, sp3, _ = v3.predict_components(fits[0], target, stale)
        da4, sp4, utilization = v4.predict_components(fits[1], target, fresh)
        brief = dict(products=target.index, order_constraints=CAPS)
        books = {"v3": v3.build_ladder_orders(brief, da3+sp3),
                 "v4": v4.build_bayesian_orders(brief, da4, sp4, utilization)}
        block = pd.DataFrame(dict(da3=da3, da4=da4, clearing=target[v3.CLEAR],
                                  spread=target[v3.SETTLE]-target[v3.CLEAR]))
        block["quote_source"] = "reconstructed"
        for model, orders in books.items():
            for side in ("buy", "sell"):
                limits = {pd.Timestamp(o.delivery_utc): o.price_eur_mwh for o in orders if o.side == side}
                block[model + "_" + side] = pd.Series(limits, dtype=float).reindex(block.index)

        date = str(day.date())
        captures = sorted(shadow_dir.glob(date + "_*.json")) if shadow_dir else []
        if date in trial_books and captures:
            capture = json.loads(captures[0].read_text())
            if capture["unpriced_in_snapshot"] and capture["book"]["day"] == date:
                for side in ("buy","sell"):
                    capture_hours = pd.date_range(day, periods=24, freq="h")
                    block["v3_" + side] = pd.Series(capture["book"][side], index=capture_hours).reindex(block.index)
                    limits = {pd.Timestamp(o["delivery_utc"]): o["price_eur_mwh"]
                              for o in trial_books[date] if o["side"] == side}
                    block["v4_" + side] = pd.Series(limits, dtype=float).reindex(block.index)
                block["quote_source"] = "captured V3, submitted V4"
        combined = combine_limits(block)
        blocks.append(combined if paper else combined.loc[complete])
    if not blocks:
        raise ValueError("No released hours for the requested dates")
    return pd.concat(blocks)


def summarize(frame):
    """Report same-tape strict fills at 1 MW with optional adverse €5 entry price."""
    rows = []
    for policy in ("v3","v4","blend","abstain"):
        cols = "blend" if policy == "abstain" else policy
        active = ~frame.opposite if policy == "abstain" else True
        for shift in (0,5):
            buy = (frame[cols+"_buy"] > frame.clearing+shift) & active
            sell = (frame[cols+"_sell"] < frame.clearing-shift) & active
            filled = buy.astype(int)-sell.astype(int)
            cash = filled*frame.spread-filled.abs()*shift
            daily = cash.groupby(frame.index.normalize()).sum()
            rows.append(dict(policy=policy, adverse_eur=shift, pnl_eur=round(cash.sum(),2),
                             mwh=int(filled.abs().sum()), worst_day=round(daily.min(),2),
                             positive_days=int((daily>0).sum()), days=len(daily)))
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", help="First UTC delivery date, inclusive")
    parser.add_argument("end", help="Last UTC delivery date, inclusive")
    parser.add_argument("--paper", action="store_true", help="Freeze one locally unpriced book to --hourly")
    parser.add_argument("--archive", type=Path, help="Historical dataset directory containing manifest.json")
    parser.add_argument("--ledger", type=Path, help="Read-only local live SQLite ledger")
    parser.add_argument("--v3-shadows", type=Path, help="Optional directory of captured incumbent books")
    parser.add_argument("--v3-ref", default=V3)
    parser.add_argument("--v4-ref", default=V4)
    parser.add_argument("--hourly", type=Path, help="Write hourly inputs, limits and provenance to this new CSV")
    args = parser.parse_args()
    v3, v4 = strategy_at(args.v3_ref), strategy_at(args.v4_ref)
    archive = args.archive or next(v3.CACHE.glob("*/manifest.json")).parent
    days = pd.date_range(args.start, args.end, freq="D", tz="UTC")
    if args.paper and (len(days) != 1 or not args.ledger or not args.hourly):
        parser.error("--paper requires a single delivery day, --ledger and --hourly")
    history, books, snapshot = load_inputs(v3, archive, args.ledger, days[0] if args.paper else None)
    scored = evaluate(v3, v4, history, books, days, args.v3_shadows, args.paper)
    if args.paper:
        scored["snapshot_utc"] = snapshot
        scored["freeze_utc"] = datetime.now(timezone.utc).isoformat()
    if args.hourly:
        scored.to_csv(args.hourly, index_label="delivery_utc", mode="x")
    if args.paper:
        print(f"Saved 24 paper hours to {args.hourly} from local snapshot {snapshot}")
        return
    print(f"{len(scored)} scored hours, {scored.index.min()} to {scored.index.max()}")
    print(summarize(scored).to_string(index=False))


if __name__ == "__main__":
    main()
