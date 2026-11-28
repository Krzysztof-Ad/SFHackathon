"""Grade upward and downward capped-V5 moves from saved predeadline book pairs."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from paper_tight_side import digest


def book_moves(native, translated):
    """Return each UTC product's common price translation after verifying every original rung."""

    def indexed(rows):
        frame = pd.DataFrame(rows)
        frame["time"] = pd.to_datetime(frame.delivery_utc, utc=True)
        return frame.sort_values(["time", "side", "price_eur_mwh"]).reset_index(
            drop=True
        )

    original, candidate = indexed(native), indexed(translated)
    identity = ["time", "side", "volume_mw"]
    if len(original) != 480 or not original[identity].equals(candidate[identity]):
        raise ValueError("Product, side, size or row count changed")
    counts = original.groupby(["time", "side"]).size()
    if (
        len(counts) != 48
        or not counts.eq(10).all()
        or not original.volume_mw.eq(6).all()
    ):
        raise ValueError("Expected full native 60 MW ladders")
    ticks = (
        ((candidate.price_eur_mwh - original.price_eur_mwh) * 10000).round().astype(int)
    )
    groups = ticks.groupby(original.time)
    if ticks.abs().max() > 50000 or not groups.nunique().eq(1).all():
        raise ValueError("Invalid capped translation")
    return groups.first()


def grade(day, directory, hourly):
    """Attach the sealed hourly decisions to both re-cleared P&Ls at published settlement."""
    receipt = json.loads((directory / f"{day}.json").read_text())
    orders = directory / f"orders-{day}.json"
    if (
        receipt.get("status") != "captured"
        or receipt["day"] != str(day)
        or receipt["policy"] != "60mw_v5_no_trail_native_cap5"
        or digest(orders) != receipt["book_sha256"]
        or pd.Timestamp(receipt["server_after_book"])
        >= pd.Timestamp(receipt["deadline"])
    ):
        raise ValueError(f"Missing valid predeadline pair on {day}")
    books = json.loads(orders.read_text())
    shift = book_moves(books["full_v3"], books["orders"])
    expected = pd.date_range(str(day), periods=24, freq="h", tz="UTC")
    if not shift.index.equals(expected):
        raise ValueError(f"Incomplete UTC day {day}")
    metrics = {}
    for key, sign in (
        ("native", pd.Series(False, index=expected)),
        ("up", shift > 0),
        ("down", shift < 0),
        ("symmetric", shift != 0),
    ):
        base = hourly.loc["full_v3"].loc[expected]
        moved = hourly.loc["orders"].loc[expected]
        if base.isna().any().any() or moved.isna().any().any():
            raise ValueError(f"Missing published marks for {day}")
        selected = moved.where(sign, base, axis=0)
        metrics[key] = {
            "cash": selected.pnl.sum(),
            "mwh": (selected.buy + selected.sell).sum(),
        }
    return pd.DataFrame(metrics).T.assign(day=day)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("start", type=pd.Timestamp)
    parser.add_argument("end", type=pd.Timestamp, help="Inclusive last delivery day")
    args = parser.parse_args()
    scores = pd.read_parquet(args.directory / "scored.parquet").set_index(["book", "t"])
    if scores.index.has_duplicates:
        raise ValueError("Duplicate scored hour and policy")
    results = pd.concat(
        grade(d.date(), args.directory, scores)
        for d in pd.date_range(args.start, args.end)
    )
    cash = results.pivot(columns="day", values="cash")
    volume = results.pivot(columns="day", values="mwh")
    edge = cash.sub(cash.loc["native"])
    stress = edge - 5 * volume.sub(volume.loc["native"])
    summary = pd.DataFrame(
        {
            "pnl": cash.sum(axis=1),
            "gross_mwh": volume.sum(axis=1),
            "paired": edge.sum(axis=1),
            "wins": (edge > 0.01).sum(axis=1),
            "ex_best_two": edge.sum(axis=1) - np.sort(edge, axis=1)[:, -2:].sum(axis=1),
            "stress5": stress.sum(axis=1),
            "stress5_ex_best_two": stress.sum(axis=1)
            - np.sort(stress, axis=1)[:, -2:].sum(axis=1),
        }
    )
    print(summary.round(2).to_string())
