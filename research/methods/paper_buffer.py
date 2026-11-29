"""Freeze two narrower 60 MW paper books using the accepted V3 gate record."""

import argparse
import hashlib
import json
import os
import sqlite3
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd


def books(raw, span_only):
    """Recover each UTC fair from the audited native grid and return three paired ladders."""
    orders = pd.DataFrame(raw)
    orders["delivery_utc"] = pd.to_datetime(orders.delivery_utc, utc=True)
    grid = np.linspace(0, 1, 10) ** 1.35
    out = []
    for hour, block in orders.groupby("delivery_utc", sort=True):
        buy = np.sort(block.loc[block.side == "buy", "price_eur_mwh"])[::-1]
        sell = np.sort(block.loc[block.side == "sell", "price_eur_mwh"])
        if buy.size != 10 or sell.size != 10 or not block.volume_mw.eq(6).all():
            raise ValueError("Incomplete 60 MW native ladder")
        center = (buy[0] + sell[0]) / 2
        native = 4.5 + 30.5 * grid
        if not np.allclose(
            [buy, sell], [center - native, center + native], atol=0.00011, rtol=0
        ):
            raise ValueError("Book differs from pinned native spacing")
        variants = {"native": [buy.tolist(), sell.tolist()]}
        cases = (
            (("span22", 4.5, 22.0), ("span14", 4.5, 14.0))
            if span_only
            else (("margin", 2.0, 30.5), ("both", 2.0, 22.0))
        )
        for name, buffer, span in cases:
            width = buffer + span * grid
            variants[name] = [
                np.round(center - width, 4).tolist(),
                np.round(center + width, 4).tolist(),
            ]
        out.append({"hour": hour.isoformat(), "prices": variants})
    if len(out) != 24:
        raise ValueError("Incomplete delivery day")
    return out


def capture(day, gates, state, dest, span_only):
    """Seal one same-round book before the official deadline, using read-only local receipts."""
    receipt = gates / f"{day}.json"
    if not receipt.is_file():
        return False
    gate = json.loads(receipt.read_bytes())
    deadline = datetime.fromisoformat(gate["deadline"])
    if datetime.now(UTC) >= deadline:
        return False
    rid = gate["round_id"]
    with sqlite3.connect(
        (state / "ledger.sqlite3").as_uri() + "?mode=ro", uri=True
    ) as db:
        row = db.execute(
            "select payload,evidence from rounds where round_id=? and state='accepted'",
            (rid,),
        ).fetchone()
    if not row:
        return False
    payload, proof = map(json.loads, row)
    if (
        proof["submission_id"] != payload["submission_id"]
        or proof["game_id"] != gate["game_id"]
        or proof["round_id"] != rid
        or datetime.fromisoformat(proof["accepted_at"]) >= deadline
    ):
        raise ValueError("Round evidence mismatch")
    raw = payload["orders"]
    for file in (state / "trials").glob(f"*/{rid}.json"):
        trial = json.loads(file.read_bytes())
        if trial["used"]:
            if trial["round_id"] != rid or datetime.fromisoformat(
                trial["captured"]
            ) >= datetime.fromisoformat(proof["accepted_at"]):
                raise ValueError("Late native shadow")
            raw = trial["full_v3"]
    rows = books(raw, span_only)
    if rows[0]["hour"][:10] != str(day):
        raise ValueError("Delivery day mismatch")
    stamp = datetime.now(UTC)
    if (
        stamp >= deadline
        or datetime.fromisoformat(gate["server_after_book"]) >= deadline
    ):
        return False
    record = dict(
        day=str(day),
        round_id=rid,
        captured=stamp.isoformat(),
        deadline=gate["deadline"],
        source_sha256=hashlib.sha256(
            json.dumps(raw, sort_keys=True).encode()
        ).hexdigest(),
        mw=6,
        rows=rows,
    )
    output = dest / f"{day}.json"
    temp = dest / f"{day}.{os.getpid()}.tmp"
    temp.write_text(json.dumps(record, separators=(",", ":")))
    try:
        if datetime.now(UTC) < deadline:
            os.link(temp, output)
    finally:
        temp.unlink()
    return output.exists()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("gates", "state", "dest"):
        p.add_argument(arg, type=Path)
    p.add_argument("--span-only", action="store_true")
    a = p.parse_args()
    a.dest.mkdir(parents=True, exist_ok=True)
    first = date(2026, 2, 12 if a.span_only else 5)
    until = time.monotonic() + 900
    while time.monotonic() < until:
        for n in range(12):
            day = first + timedelta(days=n)
            if not (a.dest / f"{day}.json").exists():
                if capture(day, a.gates, a.state, a.dest, a.span_only):
                    print(day, "sealed", flush=True)
        if (a.dest / f"{first + timedelta(days=11)}.json").exists():
            break
        time.sleep(0.7)
