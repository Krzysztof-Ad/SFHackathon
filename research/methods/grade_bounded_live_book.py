"""Reconcile a supervised simulation book with the native book saved before its submission."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd


def grade(state, curves, trial, auction):
    """Return paired hourly cash and fill bounds for the trial's completed, accepted rounds."""
    marks = []
    with sqlite3.connect(
        (state / "ledger.sqlite3").as_uri() + "?mode=ro", uri=True
    ) as db:
        rounds = db.execute(
            """
            SELECT t.round_id, r.evidence, s.data, s.complete
            FROM trial_rounds t JOIN rounds r USING(round_id)
            LEFT JOIN results s USING(round_id)
            WHERE t.trial_id=? AND r.state='accepted' ORDER BY t.rowid
        """,
            (trial,),
        ).fetchall()
    if not rounds:
        raise ValueError("No accepted trial book")
    for rid, raw_evidence, raw, completed in rounds:
        if not completed:
            raise ValueError(f"Awaiting full settlement for {rid}")
        receipt, official = json.loads(raw_evidence), json.loads(raw)
        proof = json.loads((state / "trials" / trial / f"{rid}.json").read_bytes())
        if (
            official.get("voided_by")
            or official["revision"] != receipt["revision"]
            or official["round_id"] != rid
            or proof["round_id"] != rid
            or pd.Timestamp(proof["captured"]) >= pd.Timestamp(receipt["accepted_at"])
        ):
            raise ValueError(f"Inconsistent audit or receipt for {rid}")
        actual = auction.order_frame(official["orders"])
        if auction.keys(actual) != auction.keys(auction.order_frame(proof["orders"])):
            raise ValueError(f"Selected book differs from official orders for {rid}")
        native = auction.order_frame(proof["full_v3"]).groupby("delivery_utc")
        start = actual.delivery_utc.min().normalize()
        markets = pd.read_parquet(
            curves
            / f"curves-{start.date()}-{(start + pd.Timedelta(days=1)).date()}.parquet"
        ).groupby("delivery_utc")
        if len(native) != 24 or actual.delivery_utc.nunique() != 24:
            raise ValueError("Missing products in accepted or native book")
        for t, own in actual.groupby("delivery_utc"):
            reference = native.get_group(t)
            buys, sells = (
                own.groupby("side")
                .filled_mw.sum()
                .reindex(["buy", "sell"], fill_value=0)
            )
            observed = own.iloc[0]
            grid = auction.normalize_prices(
                *markets.get_group(t)[auction.CURVES].to_numpy().T
            )
            residual, _ = auction.validate_reinsertion(
                grid,
                auction.arrays(own),
                observed.day_ahead_price_eur_mwh,
                (buys, sells),
            )
            actual_cash = own.pnl_eur.sum()
            changed = auction.keys(own) != auction.keys(reference)
            if changed:
                price, (b0, b1), (s0, s1) = auction.fill_bounds(
                    residual, auction.arrays(reference)
                )
                spread = observed.realised_price_eur_mwh - price
                low, high = sorted(((b0 - s1) * spread, (b1 - s0) * spread))
                native_cash, native_net = (b0 - s0) * spread, b0 - s0
            else:
                low = high = native_cash = actual_cash
                native_net = buys - sells
            marks.append(
                (
                    rid,
                    t,
                    actual_cash,
                    native_cash,
                    abs(buys - sells - native_net),
                    low,
                    high,
                    changed,
                )
            )
    return pd.DataFrame(
        marks,
        columns=[
            "round",
            "hour",
            "actual",
            "native",
            "changed_net_mwh",
            "native_low",
            "native_high",
            "quotes_changed",
        ],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("engine", "state", "curves"):
        p.add_argument(name, type=Path)
    p.add_argument("trial")
    p.add_argument("output", type=Path)
    args = p.parse_args()
    sys.path.insert(0, str(args.engine))
    import score_wider_phase

    rows = grade(args.state, args.curves, args.trial, score_wider_phase)
    rows.to_csv(args.output, index=False, float_format="%.6f")
    print(rows.groupby("round").sum(numeric_only=True).round(2).to_string())
