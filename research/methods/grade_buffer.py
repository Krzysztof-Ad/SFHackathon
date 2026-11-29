"""Compare frozen buffered books with native V3 on the same official settled curves."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def grade(receipt, state, curves, auction):
    """Return paired hourly P&L and net MW under unchanged rival orders and signed feedback."""
    record = json.loads(receipt.read_bytes())
    if pd.Timestamp(record["captured"]) >= pd.Timestamp(record["deadline"]):
        raise ValueError("Late receipt")
    with sqlite3.connect(
        (state / "ledger.sqlite3").as_uri() + "?mode=ro", uri=True
    ) as db:
        row = db.execute(
            "select data from results where complete=1 and round_id=?",
            (record["round_id"],),
        ).fetchone()
    if row is None:
        raise FileNotFoundError("Awaiting full settlement")
    result = json.loads(row[0])
    if result.get("voided_by") or result["round_id"] != record["round_id"]:
        raise ValueError("Invalid official result")
    actual = auction.order_frame(result["orders"]).groupby("delivery_utc")
    day = pd.Timestamp(record["day"])
    curve = pd.read_parquet(
        curves / f"curves-{day.date()}-{(day + pd.Timedelta(days=1)).date()}.parquet"
    ).groupby("delivery_utc")
    size = np.full(10, record["mw"])
    rows = []
    for entry in record["rows"]:
        hour = pd.Timestamp(entry["hour"])
        own = actual.get_group(hour)
        mark = own.realised_price_eur_mwh.iloc[0]
        filled = (
            own.groupby("side").filled_mw.sum().reindex(["buy", "sell"], fill_value=0)
        )
        net_actual = filled.buy - filled.sell
        grid = auction.normalize_prices(
            *curve.get_group(hour)[auction.CURVES].to_numpy().T
        )
        residual, _ = auction.validate_reinsertion(
            grid,
            auction.arrays(own),
            own.day_ahead_price_eur_mwh.iloc[0],
            tuple(filled),
        )
        measures = {}
        for name, (buys, sells) in entry["prices"].items():
            price, (b0, b1), (s0, s1) = auction.fill_bounds(
                residual, (np.asarray(buys), np.asarray(sells), size, size)
            )
            if b1 - b0 + s1 - s0 > 0.00201:
                raise ValueError(f"Ambiguous queue tie on {hour} {name}")
            net = b0 - s0
            raw = net * (mark - price)
            measures[name] = (
                raw,
                raw - 0.01843 * net * (net - net_actual),
                net,
                b0 + s0,
                price,
            )
        base_raw, base_feedback, base_net, base_gross, base_price = measures["native"]
        for name, (raw, feedback, net, gross, price) in measures.items():
            changed = abs(net - base_net)
            rows.append(
                dict(
                    day=record["day"],
                    hour=hour,
                    book=name,
                    raw_cash=raw,
                    raw_edge=raw - base_raw,
                    extra_position_edge=(net - base_net) * (mark - base_price),
                    clearing_move_edge=-net * (price - base_price),
                    feedback_edge=feedback - base_feedback,
                    changed_mwh=changed,
                    extra_fills=gross - base_gross,
                )
            )
    return pd.DataFrame(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("engine", "receipts", "state", "curves", "output"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    sys.path.insert(0, str(a.engine))
    import score_wider_phase as auction

    days = []
    for path in sorted(a.receipts.glob("????-??-??.json")):
        try:
            days.append(grade(path, a.state, a.curves, auction))
        except FileNotFoundError:
            print("Awaiting", path.stem)
    if days:
        hourly = pd.concat(days)
        daily = hourly.groupby(["day", "book"], as_index=False).sum(numeric_only=True)
        for cost in (5, 15):
            daily[f"stress{cost}"] = daily.feedback_edge - cost * daily.changed_mwh
        daily.to_csv(a.output, index=False, float_format="%.4f")
        print(daily.groupby("book").sum(numeric_only=True).round().to_string())
