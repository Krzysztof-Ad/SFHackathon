"""Freeze and re-clear a pre-gate reduction in selected Prague-morning sell quantities."""

import argparse
import hashlib
import json
import sqlite3
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd


def gate_book(args, db, day):
    """Validate native and original V5 sources and select only the four local morning products."""
    from agreement import build
    from io import BytesIO

    proof, native, _, _, _, _ = build(args, db, day)
    raw = (args.forward / f"forecast-{day.date()}.parquet").read_bytes()
    if hashlib.sha256(raw).hexdigest() != proof["forecast_sha256"]:
        raise ValueError("Changed V5 forecast")
    forecast = pd.read_parquet(
        BytesIO(raw), columns=["physical_spread"]
    ).physical_spread
    local = forecast.index.tz_convert("Europe/Prague")
    morning = forecast[(local.hour >= 6) & (local.hour < 10)]
    if len(morning) != 4 or not np.isfinite(morning).all():
        raise ValueError("Incomplete morning")
    receipt = {
        k: proof[k]
        for k in (
            "day",
            "round",
            "deadline",
            "source_utc",
            "forecast_sha256",
            "native_sha256",
        )
    }
    receipt["hours"] = [t.isoformat() for t in morning.index]
    receipt["spread"] = morning.tolist()
    receipt["halve"] = (morning > 5).tolist()
    return receipt, native, morning


def capture(args, db, days):
    """Register the selected hour masks and source hashes before the official deadline."""
    args.receipts.mkdir(exist_ok=True, parents=True)
    stop = time.monotonic() + 550
    while time.monotonic() < stop:
        for day in days:
            dest = args.receipts / f"{day.date()}.json"
            gate = args.forward / dest.name
            if dest.exists() or not gate.exists():
                continue
            if pd.Timestamp.now(tz="UTC") >= pd.Timestamp(
                json.loads(gate.read_bytes())["deadline"]
            ):
                continue
            try:
                proof, _, _ = gate_book(args, db, day)
            except (FileNotFoundError, KeyError, ValueError):
                continue
            now = pd.Timestamp.now(tz="UTC")
            if now >= pd.Timestamp(proof["deadline"]):
                continue
            proof["captured"] = str(now)
            with dest.open("x") as file:
                json.dump(proof, file)
            print(day.date(), sum(proof["halve"]), "selected", flush=True)
        if (args.receipts / f"{days[-1].date()}.json").exists():
            break
        time.sleep(0.5)


def grade(args, db, days):
    """Re-clear the two alternative volumes and value each fill at its own auction price."""
    import score_wider_phase as auction

    rows = []
    for d in days:
        try:
            proof, native, morning = gate_book(args, db, d)
        except (KeyError, ValueError, FileNotFoundError):
            continue
        if args.sealed:
            f = args.receipts / f"{d.date()}.json"
            if not f.exists():
                continue
            saved = json.loads(f.read_bytes())
            if (
                pd.Timestamp(saved.pop("captured")) >= pd.Timestamp(proof["deadline"])
                or saved != proof
            ):
                raise ValueError("Changed pre-gate rule or sources")
        name = f"curves-{d.date()}-{(d + pd.Timedelta(days=1)).date()}.parquet"
        path = next((p / name for p in args.curves if (p / name).exists()), None)
        row = db.execute(
            "select data from results where round_id=? and complete=1",
            (proof["round"],),
        ).fetchone()
        if path is None or not row:
            continue
        settled = json.loads(row[0])
        if settled.get("voided_by") or not settled["score"]["pnl_complete"]:
            continue
        tape = pd.read_parquet(path).groupby("delivery_utc")
        own = auction.order_frame(settled["orders"]).groupby("delivery_utc")
        for t, pred in morning.items():
            o = own.get_group(t)
            b, s = (
                o.groupby("side").filled_mw.sum().reindex(["buy", "sell"], fill_value=0)
            )
            mark = o.realised_price_eur_mwh.iloc[0]
            grid = auction.normalize_prices(
                *tape.get_group(t)[auction.CURVES].to_numpy().T
            )
            residual, _ = auction.validate_reinsertion(
                grid, auction.arrays(o), o.day_ahead_price_eur_mwh.iloc[0], (b, s)
            )
            prices = (native["buy"][t.hour], native["sell"][t.hour])
            values = []
            for vol in [6, 3]:
                price, (lo, hi), (so, sh) = auction.fill_bounds(
                    residual, (*prices, np.full(10, 6), np.full(10, vol))
                )
                if hi - lo + sh - so > 0.00201:
                    raise ValueError(f"Ambiguous queue {t}")
                net = lo - so
                cash = net * (mark - price)
                values.append((cash, cash - 0.01843 * net * (net - b + s), net, price))
            raw, adj, net0, price0 = values[0]
            new, feedback, net1, _ = values[1]
            rows.append(
                dict(
                    day=str(d.date()),
                    hour=t,
                    local_hour=t.tz_convert("Europe/Prague").hour,
                    forecast=pred,
                    selected=pred > 5,
                    realised_spread=mark - price0,
                    native=raw,
                    increment=new - raw,
                    feedback=feedback - adj,
                    changed=abs(net1 - net0),
                )
            )
    out = pd.DataFrame(rows)
    if out.empty:
        raise ValueError("Awaiting evidence")
    out.to_csv(args.output, index=False, float_format="%.6f")
    for label, q in (("unconditional", out), ("triggered", out[out.selected])):
        print(
            label,
            len(q),
            "hours",
            round(q.increment.sum()),
            round(q.feedback.sum()),
            "stress5",
            round((q.feedback - 5 * q.changed).sum()),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["capture", "grade"])
    p.add_argument("first")
    p.add_argument("last")
    for k in ("library", "engine", "ledger", "forward", "receipts", "output"):
        p.add_argument(k, type=Path)
    p.add_argument("curves", type=Path, nargs="*")
    p.add_argument("--sealed", action="store_true")
    a = p.parse_args()
    sys.path[:0] = [str(a.library), str(a.engine)]
    with sqlite3.connect(a.ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        days = pd.date_range(a.first, a.last, tz="UTC")
        if a.mode == "capture":
            capture(a, db, days)
        else:
            grade(a, db, days)
