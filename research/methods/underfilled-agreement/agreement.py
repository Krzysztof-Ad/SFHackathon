"""Capture and re-clear one changed native rung in pre-gate V3/V5 agreement hours."""

import argparse
import hashlib
import json
import sqlite3
import sys
import time
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from grade_frozen_physical_book import book_for_day

DAY = pd.Timedelta(days=1)


def sha(raw):
    """Fingerprint bytes without exposing archive URLs or account credentials."""
    return hashlib.sha256(raw).hexdigest()


def native_for(args, db, receipt):
    """Read the accepted native payload or the corresponding pre-acceptance pinned V3 trial shadow."""
    rid = receipt["round_id"]
    row = db.execute(
        "SELECT payload,evidence FROM rounds WHERE round_id=? AND state='accepted'",
        (rid,),
    ).fetchone()
    if row is None:
        raise ValueError("Missing accepted book")
    payload, proof = map(json.loads, row)
    deadline = pd.Timestamp(receipt["deadline"])
    accepted = pd.Timestamp(proof["accepted_at"])
    if (
        accepted >= deadline
        or proof["round_id"] != rid
        or proof["game_id"] != receipt["game_id"]
    ):
        raise ValueError("Invalid round acceptance")
    native = payload["orders"]
    trial = db.execute(
        "SELECT trial_id FROM trial_rounds WHERE round_id=?", (rid,)
    ).fetchone()
    if trial:
        shadow = json.loads(
            (args.ledger.parent / "trials" / trial[0] / f"{rid}.json").read_bytes()
        )
        if pd.Timestamp(shadow["captured"]) >= accepted or shadow["round_id"] != rid:
            raise ValueError("Invalid pre-gate trial reference")
        if shadow["used"]:
            native = shadow["full_v3"]
    orders = pd.DataFrame(native)
    orders["hour"] = pd.to_datetime(orders.delivery_utc, utc=True)
    levels = {}
    for side in ("buy", "sell"):
        side_rows = orders[orders.side.eq(side)].sort_values(
            ["hour", "price_eur_mwh"], ascending=[True, side == "sell"]
        )
        if (
            len(side_rows) != 240
            or not side_rows.volume_mw.eq(6).all()
            or not side_rows.groupby("hour").size().eq(10).all()
        ):
            raise ValueError("Invalid native grid")
        levels[side] = side_rows.price_eur_mwh.to_numpy().reshape(24, 10)
    if not pd.DatetimeIndex(side_rows.hour.unique()).equals(
        pd.date_range(
            pd.Timestamp(receipt["delivery_day"], tz="UTC"), periods=24, freq="h"
        )
    ):
        raise ValueError("Unexpected native delivery products")
    return levels, sha(json.dumps(native, sort_keys=True).encode())


def build(args, db, day):
    """Apply the registered direction and underfill thresholds to 24 gate-sealed price grids."""
    date = day.date()
    receipt, physical = book_for_day(date, args.forward)
    native, native_hash = native_for(args, db, receipt)
    raw = (args.forward / f"forecast-{date}.parquet").read_bytes()
    forecast = pd.read_parquet(BytesIO(raw))
    hours = pd.date_range(day, periods=24, freq="h")
    if (
        sha(raw) != receipt["forecast_sha256"]
        or not forecast.index.equals(hours)
        or pd.Timestamp(receipt["gate"]) != day - DAY / 2
        or not np.isfinite(forecast.da).all()
    ):
        raise ValueError("Invalid physical DA forecast")
    da = forecast.da.to_numpy()[:, None]
    physical = {
        col: physical[col].to_numpy().reshape(24, 10) for col in ("buy", "sell", "mw")
    }
    nb, ns = native["buy"], native["sell"]
    pb, ps, weights = physical["buy"], physical["sell"], physical["mw"]
    vn = 6 * ((nb > da).sum(axis=1) - (ns < da).sum(axis=1))
    pn = ((pb > da) * weights).sum(axis=1) - ((ps < da) * weights).sum(axis=1)
    chosen = {side: grid.copy() for side, grid in native.items()}
    direction = np.zeros(24, dtype=int)
    gates = (vn * pn > 0) & (abs(vn) <= 18) & (abs(pn) >= 30 - 1e-9)
    caps = receipt["order_constraints"]
    for i in np.flatnonzero(gates):
        ref = da[i, 0]
        if vn[i] > 0:
            prices = pb[i][(pb[i] > ref) & (pb[i] > nb[i, -1]) & (pb[i] < ns[i, 0])]
            if len(prices) and nb[i, -1] <= ref:
                chosen["buy"][i, -1] = prices.min()
                direction[i] = 1
        else:
            prices = ps[i][(ps[i] < ref) & (ps[i] < ns[i, -1]) & (ps[i] > nb[i, 0])]
            if len(prices) and ns[i, -1] >= ref:
                chosen["sell"][i, -1] = prices.max()
                direction[i] = -1
    delta = (
        6 * ((chosen["buy"] > da).sum(axis=1) - (chosen["sell"] < da).sum(axis=1)) - vn
    )
    if (
        not np.array_equal(delta, 6 * direction)
        or (chosen["buy"].max(axis=1) >= chosen["sell"].min(axis=1)).any()
        or any(
            not np.isfinite(x).all()
            or x.min() < caps["price_floor_eur_mwh"]
            or x.max() > caps["price_cap_eur_mwh"]
            for x in chosen.values()
        )
    ):
        raise ValueError("Invalid adjusted book")
    record = dict(
        day=str(date),
        round=receipt["round_id"],
        gate=receipt["gate"],
        deadline=receipt["deadline"],
        source_utc=receipt["server_after_book"],
        forecast_sha256=receipt["forecast_sha256"],
        v5_sha256=receipt["no_trail_sha256"],
        native_sha256=native_hash,
        direction=direction.tolist(),
        buy=chosen["buy"].tolist(),
        sell=chosen["sell"].tolist(),
        mw_per_rung=6,
    )
    return record, native, physical, da.ravel(), vn, pn


def capture(args, db):
    """Seal full candidate books before each source deadline and retain explicit missed gates."""
    folder = HERE / "forward"
    folder.mkdir(exist_ok=True)
    for day in pd.date_range(args.first, args.last, tz="UTC"):
        path = folder / f"{day.date()}.json"
        while not path.exists():
            try:
                record, *_ = build(args, db, day)
                now = pd.Timestamp.now(tz="UTC")
                if now >= pd.Timestamp(record["deadline"]):
                    raise ValueError("Deadline passed")
                record["local_utc"] = now.isoformat()
                with path.open("x") as f:
                    json.dump(record, f, allow_nan=False)
                print(
                    record["day"],
                    sum(abs(x) for x in record["direction"]),
                    "changed hours",
                    flush=True,
                )
            except (FileNotFoundError, ValueError) as exc:
                refs = sorted(args.forward.glob("20??-??-??.json"))
                if refs and refs[-1].stem > str(day.date()):
                    path.write_text(json.dumps(dict(day=str(day.date()), gap=str(exc))))
                    break
                time.sleep(0.3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["capture", "grade"])
    parser.add_argument("first")
    parser.add_argument("last")
    parser.add_argument(
        "--forward", type=Path, default=Path("/private/tmp/sfh-thermal-gate/v5/forward")
    )
    parser.add_argument(
        "--ledger",
        type=Path,
        default=Path.home() / ".local/state/sfhackathon/live/ledger.sqlite3",
    )
    parser.add_argument(
        "--curves", type=Path, default=Path("/private/tmp/sfh-thermal-gate")
    )
    parser.add_argument(
        "--engine",
        type=Path,
        default=Path("/private/tmp/sfh-public-rally/research/methods"),
    )
    parser.add_argument("--sealed", action="store_true")
    parser.add_argument("--output", type=Path, default=HERE / "historical.csv")
    args = parser.parse_args()
    with sqlite3.connect(args.ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        if args.mode == "capture":
            capture(args, db)
        else:
            from grade import grade

            grade(args, db, build)
