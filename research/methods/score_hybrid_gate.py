"""Re-clear predeadline V3/thermal switch receipts and their controls on released curves."""

import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from paper_hybrid_gate import STATE, THERMAL_SHA, THRESHOLD, V3


def score(receipt, inputs, db, clear_book, remove_team):
    """Return the completed day's four hypothetical books in EUR or None while awaiting release."""
    day = pd.Timestamp(receipt["day"], tz="UTC")
    rid = receipt["round_id"]
    thermal_path = inputs / f"forward-{day.date()}.parquet"
    thermal_receipt = json.loads(thermal_path.with_suffix(".json").read_text())
    if (
        receipt["v3_release"] != V3
        or receipt["thermal_model"] != THERMAL_SHA
        or thermal_receipt["model_sha256"] != THERMAL_SHA
        or pd.Timestamp(thermal_receipt["server_after_book"])
        > pd.Timestamp(receipt["server_observed"])
        or receipt["threshold"] != THRESHOLD
        or receipt["use_thermal"]
        != (abs(receipt["released_24h_mean_spread"]) > THRESHOLD)
        or pd.Timestamp(receipt["server_observed"]) >= pd.Timestamp(receipt["deadline"])
        or pd.Timestamp(receipt["gate"]) != day - pd.Timedelta(hours=12)
        or thermal_receipt["round_id"] != rid
        or thermal_receipt["game_id"] != receipt["game_id"]
        or receipt["source_book"]
        != hashlib.sha256(thermal_path.read_bytes()).hexdigest()
    ):
        raise ValueError("Frozen gate receipt failed validation")
    row = db.execute(
        "SELECT data FROM results WHERE round_id=? AND complete=1", (rid,)
    ).fetchone()
    cf = inputs / f"curves-{day.date()}-{(day + pd.Timedelta(days=1)).date()}.parquet"
    if not row or not cf.is_file():
        return None
    official = json.loads(row[0])
    if (
        official["round_id"] != rid
        or str(official["game_id"]) != receipt["game_id"]
        or official.get("voided_by")
    ):
        raise ValueError("Official results belong to a different or voided auction")
    if (
        "accepted_revision" in receipt
        and official["revision"] != receipt["accepted_revision"]
    ):
        raise ValueError("A replacement book superseded the observed accepted revision")
    if receipt.get("v3_provenance", "").startswith("official accepted book"):
        from paper_hybrid_gate import order_key

        if sorted(map(order_key, receipt["v3"])) != sorted(
            map(order_key, official["orders"])
        ):
            raise ValueError("Official final orders differ from recorded baseline")
    curves = pd.read_parquet(cf).groupby("delivery_utc")
    team = pd.DataFrame(official["orders"])
    team["hour"] = pd.to_datetime(team.delivery_utc, utc=True)
    team = team.set_index(["hour", "side"], verify_integrity=True)
    regular = pd.DataFrame(receipt["v3"])
    regular["hour"] = pd.to_datetime(regular.delivery_utc, utc=True)
    base = regular.pivot(index="hour", columns="side", values="price_eur_mwh")
    thermal = pd.DataFrame(receipt["thermal"])
    thermal.index = pd.to_datetime(thermal.pop("hour"), utc=True)
    original = pd.read_parquet(thermal_path)
    if (
        not base.index.equals(pd.date_range(day, periods=24, freq="h"))
        or not thermal.index.equals(base.index)
        or not np.array_equal(
            thermal[["bid", "ask"]].to_numpy(),
            original[["buy_limit", "sell_limit"]].to_numpy(),
        )
        or not original.trail.eq(receipt["released_24h_mean_spread"]).all()
    ):
        raise ValueError("Frozen challenger or delivery grid changed")
    cash = {"v3": 0.0, "thermal": 0.0, "midpoint": 0.0}
    weight = receipt.get("thermal_weight")
    if weight is not None:
        level = abs(receipt["released_24h_mean_spread"])
        if abs(weight - level / (level + THRESHOLD)) > 1e-12:
            raise ValueError("Incorrect predeadline blend weight")
        cash["soft"] = 0.0
    for hour, row in base.iterrows():
        actual = team.loc[hour]
        buy, sell = actual.loc["buy"], actual.loc["sell"]
        grid = remove_team(
            *curves.get_group(hour)[
                ["price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"]
            ]
            .to_numpy()
            .T,
            buy,
            sell,
            buy.day_ahead_price_eur_mwh,
        )
        bid, ask = thermal.loc[hour, ["bid", "ask"]]
        books = [
            ("v3", row.buy, row.sell),
            ("thermal", bid, ask),
            ("midpoint", (bid + row.buy) / 2, (ask + row.sell) / 2),
        ]
        if weight is not None:
            books.append(
                (
                    "soft",
                    row.buy + weight * (bid - row.buy),
                    row.sell + weight * (ask - row.sell),
                )
            )
        for name, b, a in books:
            price, bf, sf = clear_book(*grid, round(b, 4), 20, round(a, 4), 20)
            cash[name] += (bf - sf) * (buy.realised_price_eur_mwh - price)
    cash["switch"] = cash["thermal" if receipt["use_thermal"] else "v3"]
    if weight is not None:
        cash["soft_edge_vs_v3"] = cash["soft"] - cash["v3"]
    if "use_confirmed_thermal" in receipt:
        direct = float(original.sp4.mean())
        expected = (
            receipt["use_thermal"] and direct * receipt["released_24h_mean_spread"] > 0
        )
        if (
            receipt["use_confirmed_thermal"] != expected
            or abs(receipt["mean_direct_spread"] - direct) > 1e-9
        ):
            raise ValueError("Forward sign confirmation disagrees with its frozen rows")
        cash["confirmed"] = cash["thermal" if expected else "v3"]
        cash["confirmed_edge_vs_v3"] = cash["confirmed"] - cash["v3"]
    return cash


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipts", type=Path)
    p.add_argument("inputs", type=Path)
    p.add_argument(
        "thermal_source", type=Path, help="Checkout of research/thermal-gate-physical"
    )
    p.add_argument("--through", help="Last simulated date inclusive (YYYY-MM-DD)")
    args = p.parse_args()
    sys.path.insert(0, str(args.thermal_source / "research/methods/thermal_gate"))
    from auction import clear_book, remove_team

    rows = []
    with sqlite3.connect(
        (STATE / "ledger.sqlite3").as_uri() + "?mode=ro", uri=True
    ) as db:
        for path in sorted(args.receipts.glob("*.json")):
            if args.through and path.stem > args.through:
                continue
            receipt = json.loads(path.read_text())
            cash = score(receipt, args.inputs, db, clear_book, remove_team)
            if cash is not None:
                rows.append(cash)
                print(
                    receipt["day"],
                    "thermal" if receipt["use_thermal"] else "V3",
                    {k: round(float(v), 2) for k, v in cash.items()},
                )
    if rows:
        frame = pd.DataFrame(rows)
        print("total", len(rows), frame.sum().round(2).to_dict())
        if "soft" in frame:
            print("soft blend days", int(frame.soft.count()))
        if "confirmed" in frame:
            print("sign-confirmation days", int(frame.confirmed.count()))
