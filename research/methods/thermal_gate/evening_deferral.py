"""Seal the preregistered evening sell deferral and its matched reverse on the original V3 ladder."""

import json
import time
import hashlib
import numpy as np
import pandas as pd
from connection import connect
from candidate import db
from native_shadow import native_arrays, trial_shadow
from outer_rung import books, V5
from short_deferral import OUT
from v5 import digest

PAPER = OUT / "evening-forward"


def levels(day, r):
    """Use the independently signed native shadow or an already accepted V3 book with its same-round gate forecast."""
    obj = books(day, r)
    if obj is None:
        with db() as conn:
            row = conn.execute(
                "select state,payload,evidence from rounds where round_id=?",
                (r["round_id"],),
            ).fetchone()
        if not row or row[0] != "accepted":
            return
        payload = json.loads(row[1])
        proof = json.loads(row[2])
        caps = r["order_constraints"]
        if (
            proof["round_id"] != r["round_id"]
            or proof["game_id"] != r["game_id"]
            or proof["submission_id"] != payload["submission_id"]
            or proof["order_count"] != 480
            or pd.Timestamp(proof["accepted_at"]) >= pd.Timestamp(r["deadline"])
            or caps["max_buy_mw_per_product"] != 60
            or caps["max_sell_mw_per_product"] != 60
            or caps["max_orders_per_side_per_product"] != 10
        ):
            return
        rows = (
            trial_shadow(r["round_id"], proof["accepted_at"], r["deadline"])
            or payload["orders"]
        )
        grid = pd.date_range(day, periods=24, freq="h", tz="UTC")
        b, s, mw = native_arrays(rows, grid)
        width = 4.5 + 30.5 * np.linspace(0, 1, 10) ** 1.35
        center = (b[:, 0] + s[:, 0]) / 2
        if (
            not np.all(mw == 6)
            or np.max(abs(b - (center[:, None] - width))) > 0.00011
            or np.max(abs(s - (center[:, None] + width))) > 0.00011
        ):
            raise ValueError(
                "Accepted native shadow does not match pinned V3 native spacing"
            )
        forecast = V5 / f"forecast-{day}.parquet"
        if digest(forecast) != r["forecast_sha256"] or pd.Timestamp(
            r["server_after_book"]
        ) >= pd.Timestamp(r["deadline"]):
            raise ValueError("Original forecast not independently sealed")
        y = pd.read_parquet(forecast, columns=["physical_spread"])
        if not y.index.equals(grid) or not np.isfinite(y.physical_spread).all():
            raise ValueError("Invalid forecast grid")
        q = pd.DataFrame(
            dict(
                buy=b.ravel(),
                sell=s.ravel(),
                mw=mw.ravel(),
                physical_spread=np.repeat(y.physical_spread.to_numpy(), 10),
            ),
            index=pd.MultiIndex.from_product([grid, range(10)], names=["t", "rung"]),
        )
        origin = hashlib.sha256((row[1] + row[2]).encode()).hexdigest()
    else:
        q, origin = obj
    q = q[["buy", "sell", "mw", "physical_spread"]].copy()
    hours = q.index.get_level_values(0).hour
    q["eligible"] = (hours >= 18) & (hours <= 23) & (q.physical_spread > 0)
    q["deferred_mw"] = q.mw.mask(q.eligible & (q.index.get_level_values(1) == 0), 0.0)
    return q, origin


def capture(client, reg):
    """Save native prices and both side volume arrays, then verify the same official round is open."""
    fp = sorted(V5.glob("20??-??-??.json"))[-1]
    r = json.loads(fp.read_text())
    day = r["delivery_day"]
    for d in pd.date_range(
        reg["start"],
        min(pd.Timestamp(reg["end"]), pd.Timestamp(day) - pd.Timedelta(days=1)),
    ):
        gap = PAPER / f"{d.date()}.json"
        if not gap.exists():
            gap.write_text(json.dumps(dict(day=str(d.date()), status="gap")))
    if not reg["start"] <= day <= reg["end"]:
        return
    proof = PAPER / f"{day}.json"
    deadline = pd.Timestamp(r["deadline"])
    if proof.exists() or pd.Timestamp.now(tz="UTC") >= deadline - pd.Timedelta(
        seconds=1
    ):
        return
    obj = levels(day, r)
    if obj is None:
        return
    q, origin = obj
    path = PAPER / f"levels-{day}.parquet"
    q.to_parquet(path)
    status = client.get_game_status()
    now = pd.Timestamp(status["server_time"])
    if (
        str(status["game"]["id"]) != r["game_id"]
        or str(status["current_round"]["id"]) != r["round_id"]
        or status["current_round"]["state"] != "open"
        or now >= deadline
    ):
        return
    with proof.open("x") as f:
        json.dump(
            dict(
                day=day,
                status="captured",
                round_id=r["round_id"],
                game_id=r["game_id"],
                gate=r["gate"],
                deadline=r["deadline"],
                server_after_book=str(now),
                levels_sha256=digest(path),
                forecast_sha256=r["forecast_sha256"],
                native_source_sha256=origin,
                qualifying_hours=int(q.eligible.sum() / 10),
            ),
            f,
        )
    print(day, now, flush=True)


if __name__ == "__main__":
    reg = json.loads((PAPER / "registration.json").read_text())
    with connect(timeout=3, max_retries=0) as client:
        while True:
            try:
                capture(client, reg)
            except Exception as e:
                print(type(e).__name__, str(e), flush=True)
            time.sleep(0.45)
