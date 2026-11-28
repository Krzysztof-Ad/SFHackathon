"""Re-clear fixed public exposure profiles and compare complete intervals to actual team returns."""

import argparse
import json
import sqlite3
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from sfhackathon.public_pattern import EXPOSURES, plan_pattern_orders


def score_day(day, source, result, curves, auction, capture=None):
    """Score four standalone books and queue bounds, restoring the observed auction first."""
    hour_grid = pd.date_range(str(day), periods=24, freq="h", tz="UTC")
    constraints = source["order_constraints"]
    brief = {
        "products": list(hour_grid.to_pydatetime()),
        "order_constraints": constraints,
    }
    books = {s: [o.to_json() for o in plan_pattern_orders(brief, s)] for s in EXPOSURES}
    if capture is not None:
        if (
            capture["books"] != books
            or capture["round_id"] != result["round_id"]
            or capture["game_id"] != result["game_id"]
            or capture["delivery_day"] != str(day)
            or max(pd.Timestamp(capture["server"]), pd.Timestamp(capture["recorded"]))
            >= pd.Timestamp(capture["deadline"])
            or pd.Timestamp(capture["deadline"])
            != pd.Timestamp(source["logged_deadline"])
        ):
            raise ValueError(f"Invalid predeadline book on {day}")
    if (
        source["round_id"] != result["round_id"]
        or result.get("voided_by")
        or not result["score"]["pnl_complete"]
    ):
        raise ValueError(f"Invalid official settlement on {day}")
    actual = auction.order_frame(result["orders"])
    if set(actual.delivery_utc) != set(hour_grid) or set(curves.delivery_utc) != set(
        hour_grid
    ):
        raise ValueError(f"Missing product on {day}")
    rows = []
    for i, hour in enumerate(hour_grid):
        own = actual[actual.delivery_utc == hour]
        clearing = own.day_ahead_price_eur_mwh.iloc[0]
        settlement = own.realised_price_eur_mwh.iloc[0]
        fills = (
            own.groupby("side").filled_mw.sum().reindex(["buy", "sell"], fill_value=0)
        )
        grid = auction.normalize_prices(
            *curves.loc[curves.delivery_utc == hour, auction.CURVES].to_numpy().T
        )
        residual, _ = auction.validate_reinsertion(
            grid, auction.arrays(own), clearing, tuple(fills)
        )
        rows.append(
            (
                hour,
                "actual",
                own.pnl_eur.sum(),
                fills.sum(),
                own.pnl_eur.sum(),
                own.pnl_eur.sum(),
            )
        )
        for style, orders in books.items():
            order = orders[i]
            price = np.array([order["price_eur_mwh"]])
            size = np.array([order["volume_mw"]])
            empty = np.array([])
            candidate = (
                (price, empty, size, empty)
                if order["side"] == "buy"
                else (empty, price, empty, size)
            )
            p, (b0, b1), (s0, s1) = auction.fill_bounds(residual, candidate)
            mark = settlement - p
            lower, upper = sorted(((b0 - s1) * mark, (b1 - s0) * mark))
            rows.append((hour, style, (b0 - s0) * mark, b0 + s0, lower, upper))
    return pd.DataFrame(rows, columns=["hour", "style", "pnl", "mwh", "low", "high"])


def compare(hourly, marks, start, stop):
    """Compare paper returns with the actual three teams over the same complete noon windows."""
    policies = list(EXPOSURES)
    peers = policies[:3]
    gains = hourly.pivot(index="hour", columns="style", values="pnl")
    volumes = hourly.pivot(index="hour", columns="style", values="mwh")
    rows = []
    covered = set()
    for t, mark in marks.loc[start:stop].iterrows():
        hours = pd.date_range(end=t, periods=int(mark.n * 24) + 1, freq="h")[:-1]
        if hours[0] < pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=1):
            continue
        cash = gains.reindex(hours)
        if cash.isna().any().any():
            continue
        if covered.intersection(hours):
            raise ValueError("Overlapping scoreboard intervals")
        covered.update(hours)
        total = cash.sum()
        if abs(total.actual - mark["2Good2BeTrue"]) > 3:
            raise ValueError(f"Official release cash differs at {t}")
        rows.append(
            {
                **{f"paper {p}": total[p] for p in policies},
                **{f"official {p}": mark[p] for p in peers},
                "actual": total.actual,
                "median_stress": total["median"]
                - 5 * volumes.loc[hours, "median"].sum(),
                "end": t,
            }
        )
    if not rows:
        raise ValueError("No matched public windows")
    expected = pd.date_range(
        pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=1),
        pd.Timestamp(stop, tz="UTC"),
        freq="h",
        inclusive="left",
    )
    if set(expected) != covered:
        raise ValueError(
            f"Missing {len(set(expected) - covered)} hours of public marks"
        )
    return pd.DataFrame(rows).set_index("end")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in (
        "auction_source",
        "papers",
        "curve_directory",
        "ledger",
        "marks",
        "output",
    ):
        p.add_argument(arg, type=Path)
    p.add_argument("start", type=pd.Timestamp)
    p.add_argument("end", type=pd.Timestamp)
    p.add_argument(
        "--frozen", type=Path, help="Require exact registered SDK books for every date"
    )
    p.add_argument(
        "--window-csv", type=Path, help="Write paired paper and official euros per release"
    )
    args = p.parse_args()
    sys.path.insert(0, str(args.auction_source / "research/methods"))
    import score_wider_phase as auction

    parts = []
    with sqlite3.connect(args.ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for d in pd.date_range(args.start, args.end).date:
            ref = json.loads((args.papers / f"ladders-{d}.json").read_text())
            row = db.execute(
                "select data from results where round_id=? and complete=1",
                (ref["round_id"],),
            ).fetchone()
            if not row:
                raise ValueError(f"Missing complete result for {d}")
            curves = pd.read_parquet(
                args.curve_directory / f"curves-{d}-{d + timedelta(days=1)}.parquet"
            )
            proof = (
                json.loads((args.frozen / f"{d}.json").read_text())
                if args.frozen
                else None
            )
            parts.append(score_day(d, ref, json.loads(row[0]), curves, auction, proof))
    hourly = pd.concat(parts, ignore_index=True)
    hourly.to_parquet(args.output, index=False)
    start = (args.start + pd.Timedelta(days=1, hours=12)).isoformat()
    stop = (args.end + pd.Timedelta(hours=12)).isoformat()
    marks = pd.read_csv(args.marks, index_col="end", parse_dates=["end"])
    frame = compare(hourly, marks, start, stop)
    if args.window_csv:
        frame.to_csv(args.window_csv, float_format="%.2f")
    print(len(frame), "matched windows", frame.index.min(), frame.index.max())
    print(frame.sum().round(2).to_string())
    print(
        "Median vs actual peers in each window:",
        {
            s: int((frame["paper median"] > frame[f"official {s}"]).sum())
            for s in list(EXPOSURES)[:3]
        },
    )
    totals = frame.sum()
    peer_max = totals[[f"official {team}" for team in list(EXPOSURES)[:3]]].max()
    print(
        "Median lift versus our team",
        round(totals["paper median"] - totals["actual"], 2),
    )
    print(
        "Median lift versus best of the three",
        round(totals["paper median"] - peer_max, 2),
    )
