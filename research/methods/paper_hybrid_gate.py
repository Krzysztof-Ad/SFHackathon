"""Freeze the April-trained thermal switch and both comparison books in open 20 MW rounds."""

import argparse
import hashlib
import json
import math
import plistlib
import sqlite3
import time
from pathlib import Path

import pandas as pd
from sf_hackathon_client import APIError
from sfhackathon import connect

V3 = "f0b3bba366e74a8fed5c0f0d91f2ba6b3863e7ff"
THERMAL_SHA = "581b7e12730760cb0d5d41410d8ac7ecb5c6f8e02f5e5547428dfc691cee31e0"
THRESHOLD = 17.515647888183594
STATE = Path.home() / ".local/state/sfhackathon/live"
SERVICE = STATE / "dev.sfhackathon.live.plist"


def order_key(order):
    """Normalize one local or SDK row to an exact hourly product, side, EUR/MWh and MW."""
    return (
        pd.Timestamp(order["delivery_utc"]),
        order["side"],
        order["price_eur_mwh"],
        order["volume_mw"],
    )


def recent_spread(snapshot, gate):
    """Return the mean of exactly the 24 finite, released hourly spreads ending at the gate."""
    hours = {}
    for row in snapshot["market"]:
        t = pd.Timestamp(row["delivery_start"])
        if not gate - pd.Timedelta(days=1) <= t < gate:
            continue
        da, settle = row["day_ahead_price_eur_mwh"], row["settlement_price_eur_mwh"]
        if (
            not row["realised_available"]
            or row["delivery_end"] != t + pd.Timedelta(hours=1)
            or t in hours
            or da is None
            or settle is None
            or not (math.isfinite(da) and math.isfinite(settle))
        ):
            return None
        hours[t] = settle - da
    if set(hours) != set(
        pd.date_range(end=gate - pd.Timedelta(hours=1), periods=24, freq="h")
    ):
        return None
    return sum(hours.values()) / 24


def capture(client, directory, output):
    """Save one matched paper decision if both complete books exist before this round's deadline."""
    status = client.get_game_status()
    r = status["current_round"]
    if not r or r["state"] != "open":
        return
    rid, day = str(r["id"]), str(r["delivery_day"])
    caps = r["order_limits"]
    if (
        caps["max_buy_mw_per_product"],
        caps["max_sell_mw_per_product"],
        caps["max_orders_per_side_per_product"],
    ) != (20, 20, 1):
        return
    gate = pd.Timestamp(day, tz="UTC") - pd.Timedelta(hours=12)
    out = output / f"{day}.json"
    receipt = directory / f"forward-{day}.json"
    if out.exists() or not receipt.is_file():
        return
    paper = json.loads(receipt.read_text())
    path = receipt.with_suffix(".parquet")
    if (
        paper["model_sha256"] != THERMAL_SHA
        or paper["round_id"] != rid
        or paper["game_id"] != str(status["game"]["id"])
        or pd.Timestamp(paper["gate"]) != gate
        or pd.Timestamp(paper["deadline"]) != r["submission_deadline"]
        or pd.Timestamp(paper["server_after_book"]) >= r["submission_deadline"]
        or hashlib.sha256(path.read_bytes()).hexdigest() != paper["price_sha256"]
    ):
        raise ValueError("Thermal book does not match this open auction")
    quotes = pd.read_parquet(path)
    with sqlite3.connect(
        (STATE / "ledger.sqlite3").as_uri() + "?mode=ro", uri=True
    ) as db:
        row = db.execute(
            """SELECT r.payload,t.trial_id FROM rounds r LEFT JOIN trial_rounds t USING(round_id)
                            WHERE r.round_id=? AND r.state='accepted' """,
            (rid,),
        ).fetchone()
    if not row:
        return
    local = json.loads(row[0])
    actual = client.get_orders(rid)
    submission = actual.get("submission") or {}
    if (
        actual.get("voided_by")
        or str(actual["round_id"]) != rid
        or str(actual["game_id"]) != paper["game_id"]
        or str(submission.get("submission_id")) != local["submission_id"]
        or sorted(map(order_key, actual["orders"]))
        != sorted(map(order_key, local["orders"]))
    ):
        return
    if row[1]:
        trial_root = STATE / "trials" / row[1]
        if (
            Path(
                plistlib.loads((trial_root / "incumbent.plist").read_bytes())[
                    "WorkingDirectory"
                ]
            ).name
            != V3
        ):
            return
        shadow_path = STATE / "trials" / row[1] / f"{rid}.json"
        original = json.loads(shadow_path.read_text()).get("full_v3", [])
    else:
        if Path(plistlib.loads(SERVICE.read_bytes())["WorkingDirectory"]).name != V3:
            return
        original = local["orders"]
    base = pd.DataFrame(original)
    if len(base) != 48 or not base.volume_mw.eq(20).all():
        return
    base["hour"] = pd.to_datetime(base.delivery_utc, utc=True)
    limits = base.pivot(index="hour", columns="side", values="price_eur_mwh")
    if (
        set(limits) != {"buy", "sell"}
        or not limits.index.equals(pd.date_range(day, periods=24, freq="h", tz="UTC"))
        or not limits.index.equals(quotes.index)
        or len(limits) != 24
    ):
        raise ValueError("V3 and thermal grids differ")
    if quotes.trail.nunique(dropna=False) != 1 or quotes.trail_hours.min() != 24:
        return
    trail = float(quotes.trail.iloc[0])
    snapshot = client.get_round_data()
    if (
        str(snapshot["as_of_round_id"]) != rid
        or str(snapshot["game_id"]) != paper["game_id"]
        or snapshot["as_of_simulated_at"] != gate
    ):
        return
    observed = recent_spread(snapshot, gate)
    if observed is None or abs(observed - trail) > 0.0002:
        return
    use_thermal = abs(trail) > THRESHOLD
    if not quotes.sp4.notna().all():
        return
    direct = float(quotes.sp4.mean())
    end = client.get_game_status()
    if (
        str(end["current_round"]["id"]) != rid
        or end["current_round"]["state"] != "open"
        or pd.Timestamp(paper["server_after_book"]) > end["server_time"]
        or end["server_time"] >= r["submission_deadline"]
    ):
        return
    payload = {
        "round_id": rid,
        "game_id": paper["game_id"],
        "day": day,
        "server_observed": end["server_time"].isoformat(),
        "deadline": r["submission_deadline"].isoformat(),
        "gate": paper["gate"],
        "threshold": THRESHOLD,
        "released_24h_mean_spread": trail,
        "use_thermal": use_thermal,
        "thermal_weight": abs(trail) / (abs(trail) + THRESHOLD),
        "mean_direct_spread": direct,
        "use_confirmed_thermal": use_thermal and direct * trail > 0,
        "v3_release": V3,
        "v3_provenance": "pinned trial incumbent and precommitted shadow"
        if row[1]
        else "official accepted book; V3 inferred from active service",
        "accepted_submission_id": local["submission_id"],
        "accepted_revision": actual["revision"],
        "accepted_at": submission["accepted_at"].isoformat(),
        "confirmed_finite_spreads": 24,
        "thermal_model": paper["model_sha256"],
        "source_book": paper["price_sha256"],
        "v3": original,
        "thermal": [
            {"hour": t.isoformat(), "bid": float(b), "ask": float(a)}
            for t, b, a in quotes[["buy_limit", "sell_limit"]].itertuples()
        ],
    }
    with out.open("x") as f:
        json.dump(payload, f, allow_nan=False)
    print(
        day,
        "thermal" if use_thermal else "V3",
        round(trail, 2),
        end["server_time"],
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--rounds", type=int, default=12)
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with connect(timeout=4, max_retries=1) as client:
        while len(list(args.output.glob("*.json"))) < args.rounds:
            try:
                capture(client, args.inputs, args.output)
            except (APIError, sqlite3.OperationalError) as error:
                print(type(error).__name__, flush=True)
            time.sleep(7)
