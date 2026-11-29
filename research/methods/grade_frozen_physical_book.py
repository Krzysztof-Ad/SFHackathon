"""Re-clear the complete pre-gate physical book, including dates without an auxiliary V3 capture."""

import argparse
import hashlib
import json
import sqlite3
import sys
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd


def book_for_day(day, forward):
    """Read the exact tapered prices and volumes and verify their gate receipt and shape."""
    receipt = json.loads((forward / f"{day}.json").read_bytes())
    raw = (forward / f"orders-no-trail-{day}.parquet").read_bytes()
    gate, deadline = pd.Timestamp(receipt["gate"]), pd.Timestamp(receipt["deadline"])
    if (
        hashlib.sha256(raw).hexdigest() != receipt["no_trail_sha256"]
        or pd.Timestamp(receipt["server_after_book"]) >= deadline
        or pd.Timestamp(receipt["model"]["end_exclusive"]) >= gate
        or receipt["delivery_day"] != str(day)
    ):
        raise ValueError(f"Invalid physical book receipt for {day}")
    levels = pd.read_parquet(BytesIO(raw))
    expected = pd.MultiIndex.from_product(
        [pd.date_range(pd.Timestamp(day, tz="UTC"), periods=24, freq="h"), range(10)]
    )
    caps = receipt["order_constraints"]
    if (
        not levels.index.equals(expected)
        or not np.isfinite(levels.to_numpy()).all()
        or not levels.mw.gt(0).all()
        or not levels.mw.groupby(level=0).sum().sub(60).abs().lt(1e-6).all()
        or min(caps["max_buy_mw_per_product"], caps["max_sell_mw_per_product"]) != 60
        or caps["max_orders_per_side_per_product"] != 10
        or levels[["buy", "sell"]].min().min() < caps["price_floor_eur_mwh"]
        or levels[["buy", "sell"]].max().max() > caps["price_cap_eur_mwh"]
    ):
        raise ValueError(f"Illegal or incomplete 60 MW physical book on {day}")
    return receipt, levels


def grade(args, auction, db):
    """Reconcile each actual result, then value the alternative on the same released settlement."""
    hours = pd.date_range(args.start, args.end, freq="h", inclusive="left", tz="UTC")
    rows = []
    for day in hours.normalize().unique():
        date = day.date()
        receipt, levels = book_for_day(date, args.forward)
        row = db.execute(
            "SELECT data FROM results WHERE round_id=? AND complete=1",
            (receipt["round_id"],),
        ).fetchone()
        if not row:
            raise ValueError(f"Unsettled delivery date {date}")
        result = json.loads(row[0])
        if (
            result["game_id"] != receipt["game_id"]
            or result.get("voided_by")
            or not result["score"]["pnl_complete"]
        ):
            raise ValueError(f"Invalid official result {date}")
        actual = auction.order_frame(result["orders"])
        trial = db.execute(
            "SELECT t.trial_id, json_extract(r.evidence, '$.accepted_at') FROM trial_rounds t "
            "JOIN rounds r USING(round_id) WHERE t.round_id=?",
            (receipt["round_id"],),
        ).fetchone()
        shadow = None
        if trial:
            path = (
                args.ledger.parent
                / "trials"
                / trial[0]
                / (receipt["round_id"] + ".json")
            )
            proof = json.loads(path.read_bytes())
            if proof["round_id"] != receipt["round_id"] or pd.Timestamp(
                proof["captured"]
            ) >= min(pd.Timestamp(trial[1]), pd.Timestamp(receipt["deadline"])):
                raise ValueError(f"Invalid native shadow for {date}")
            if proof["used"]:
                shadow = auction.order_frame(proof["full_v3"]).groupby("delivery_utc")
        markets = pd.read_parquet(
            args.curves / f"curves-{date}-{(day + pd.Timedelta(days=1)).date()}.parquet"
        ).groupby("delivery_utc")
        for t, own in actual.groupby("delivery_utc"):
            if t < hours[0] or t > hours[-1]:
                continue
            buys, sells = (
                own.groupby("side")
                .filled_mw.sum()
                .reindex(["buy", "sell"], fill_value=0)
            )
            grid = auction.normalize_prices(
                *markets.get_group(t)[auction.CURVES].to_numpy().T
            )
            stripped, _ = auction.validate_reinsertion(
                grid,
                auction.arrays(own),
                own.iloc[0].day_ahead_price_eur_mwh,
                (buys, sells),
            )
            q = levels.loc[t]
            price, (b0, b1), (s0, s1) = auction.fill_bounds(
                stripped, (q.buy.values, q.sell.values, q.mw.values, q.mw.values)
            )
            spread = own.iloc[0].realised_price_eur_mwh - price
            net, actual_net = b0 - s0, buys - sells
            low, high = sorted(((b0 - s1) * spread, (b1 - s0) * spread))
            native_cash, native_net = own.pnl_eur.sum(), actual_net
            if shadow is not None:
                native = shadow.get_group(t)
                if auction.keys(native) != auction.keys(own):
                    clear, (nb, _), (ns, _) = auction.fill_bounds(
                        stripped, auction.arrays(native)
                    )
                    native_net = nb - ns
                    native_cash = native_net * (
                        own.iloc[0].realised_price_eur_mwh - clear
                    )
            rows.append(
                (
                    t,
                    own.pnl_eur.sum(),
                    buys + sells,
                    actual_net,
                    net * spread,
                    b0 + s0,
                    net,
                    low,
                    high,
                    native_cash,
                    native_net,
                )
            )
    frame = pd.DataFrame(
        rows,
        columns=[
            "hour",
            "actual",
            "actual_mwh",
            "actual_net",
            "physical",
            "physical_mwh",
            "physical_net",
            "low",
            "high",
            "native",
            "native_net",
        ],
    )
    if not pd.DatetimeIndex(frame.hour).equals(hours):
        raise ValueError("Missing or duplicated hourly comparisons")
    return frame


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for directory in ("engine", "forward", "curves", "ledger", "output"):
        p.add_argument(directory, type=Path)
    p.add_argument("start")
    p.add_argument("end")
    args = p.parse_args()
    sys.path.insert(0, str(args.engine))
    import score_wider_phase

    with sqlite3.connect(args.ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        grade(args, score_wider_phase, db).to_parquet(args.output, index=False)
