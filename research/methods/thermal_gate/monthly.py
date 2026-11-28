"""Fit and paper-price monthly versions of the same physical specification on the frozen observer's inputs."""

import argparse
import hashlib
import json
import os
import pickle
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from candidate import DAY, HOUR, gates, fit_prices, predict, v
from physical import fit_physical, phys_forecast
from connection import connect
from frozen import DATA, HERE, load_model

MONTHS = Path(os.environ.get("SFH_THERMAL_MONTHS", DATA / "monthly"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fit(month):
    """Fit on hourly outcomes ending by 12 UTC on D−2, allowing completion before the first auction of the month."""
    d = pd.Timestamp(month, tz="UTC")
    if d.day != 1:
        raise ValueError("Use a month-start UTC date")
    dest = MONTHS / d.strftime("%Y-%m")
    dest.mkdir(exist_ok=True, parents=True, mode=0o700)
    if (dest / "receipt.json").exists():
        return
    h, q = gates()
    cutoff = d - 36 * HOUR
    h = h[h.index < cutoff].dropna(subset=[v.SETTLE, v.CLEAR])
    q = q[q.index < cutoff]
    if h.index.max() != cutoff - HOUR:
        raise ValueError("Released training labels have not reached the fixed cutoff")
    h.to_parquet(dest / "training.parquet")
    q.to_parquet(dest / "prompt.parquet")
    (dest / "model-refit.pkl").write_bytes(pickle.dumps(fit_prices(h, q)))
    (dest / "physical-refit.pkl").write_bytes(pickle.dumps(fit_physical(h)))
    artifacts = {
        name: digest(dest / name)
        for name in [
            "model-refit.pkl",
            "physical-refit.pkl",
            "training.parquet",
            "prompt.parquet",
        ]
    }
    proof = dict(
        month=str(d.date()),
        fit_cutoff=str(cutoff),
        actual_last=str(h.index.max()),
        hours=len(h),
        freeze_utc=datetime.now(timezone.utc).isoformat(),
        sha256=artifacts,
    )
    (dest / "receipt.pending").write_text(json.dumps(proof, indent=2))
    (dest / "receipt.pending").replace(dest / "receipt.json")


def models(dest):
    """Load the fitted monthly model only when its bytes match the fit receipt."""
    proof = json.loads((dest / "receipt.json").read_text())
    result = []
    for name in ["model-refit.pkl", "physical-refit.pkl"]:
        if digest(dest / name) != proof["sha256"][name]:
            raise ValueError("Monthly fit digest changed")
        result.append(pickle.loads((dest / name).read_bytes()))
    return result, proof


def price(h, q, day, estimators, caps):
    idx = pd.date_range(day, periods=24, freq="h")
    ctx = h[(h.index >= day - 45 * DAY) & (h.index < day)].copy()
    ctx.loc[
        ctx.index >= day - 12 * HOUR,
        [v.SETTLE, "demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"],
    ] = np.nan
    grid = predict(h, q, idx, estimators[0], caps)
    blend, pure, _ = phys_forecast(h.loc[idx], ctx, estimators[1])
    grid["sp2"] = blend
    grid["sp2physical"] = pure
    width = (grid.sell_limit - grid.buy_limit) / 2
    center = grid.da + np.clip(2 * blend, -35, 35)
    grid["phys_buy"] = (
        (center - width)
        .clip(caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"])
        .round(4)
    )
    grid["phys_sell"] = (
        (center + width)
        .clip(caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"])
        .round(4)
    )
    return grid


def capture(client, src):
    """Price the most recent open gate snapshot and obtain an independent server timestamp after saving the book."""
    day = pd.Timestamp(src.stem[7:], tz="UTC")
    dest = MONTHS / day.strftime("%Y-%m")
    origin = DATA / f"forward-{day.date()}.json"
    out = dest / f"forward-{day.date()}.parquet"
    if (
        not origin.exists()
        or not (dest / "receipt.json").exists()
        or out.with_suffix(".json").exists()
    ):
        return
    original = json.loads(origin.read_text())
    if datetime.now(timezone.utc) >= pd.Timestamp(original["deadline"]):
        return
    caps = original.get(
        "order_constraints", dict(price_floor_eur_mwh=-500, price_cap_eur_mwh=1200)
    )
    estimates, fit_proof = models(dest)
    q = pd.read_parquet(src.with_name(f"prompt-{day.date()}.parquet"))
    f = price(pd.read_parquet(src), q, day, estimates, caps)
    f.to_parquet(out)
    after = client.get_game_status()
    if (
        after["current_round"]["id"] != original["round_id"]
        or after["current_round"]["state"] != "open"
        or after["server_time"] >= pd.Timestamp(original["deadline"])
    ):
        out.unlink()
        return
    proof = dict(
        original,
        source_receipt_sha256=digest(origin),
        server_after_book=str(after["server_time"]),
        price_sha256=digest(out),
        month_fit=fit_proof,
        model_sha256=fit_proof["sha256"]["model-refit.pkl"],
        phys_sha256=fit_proof["sha256"]["physical-refit.pkl"],
    )
    tmp = out.with_suffix(".pending")
    tmp.write_text(json.dumps(proof, indent=2))
    tmp.replace(out.with_suffix(".json"))
    print("monthly predeadline", day.date(), after["server_time"], flush=True)


def watch():
    """Capture eligible one-row rounds and prepare the next month's fit one simulated day in advance."""
    fitting = None
    with connect(timeout=3, max_retries=0) as client, threadpool_limits(limits=1):
        while True:
            if list((DATA / "multirow").glob("centers-*.json")):
                return
            paths = sorted((DATA / "gate-inputs").glob("hourly-*"))
            if paths:
                try:
                    capture(client, paths[-1])
                    day = pd.Timestamp(paths[-1].stem[7:])
                    next_day = day + DAY
                    if (
                        next_day.day == 1
                        and not (
                            MONTHS / next_day.strftime("%Y-%m") / "receipt.json"
                        ).exists()
                        and (fitting is None or fitting.poll() is not None)
                    ):
                        fitting = subprocess.Popen(
                            [
                                sys.executable,
                                str(HERE / "monthly.py"),
                                "fit",
                                str(next_day.date()),
                            ]
                        )
                except Exception as exc:
                    print(type(exc).__name__, str(exc), flush=True)
            time.sleep(1)


def replay(month):
    """Reconstruct frozen and monthly books on identical complete delivery days for paired scoring."""
    first = pd.Timestamp(month, tz="UTC")
    dest = MONTHS / first.strftime("%Y-%m")
    h, q = gates()
    caps = dict(price_floor_eur_mwh=-500, price_cap_eur_mwh=1200)
    for label, pair in [
        ("monthly", models(dest)[0]),
        ("frozen", [load_model("model.pkl"), load_model("physical.pkl")]),
    ]:
        frames = []
        for day in pd.date_range(first, first + pd.offsets.MonthEnd(0), freq="D"):
            ev = h[(h.index >= day) & (h.index < day + DAY)]
            if len(ev) == 24 and ev[v.SETTLE].notna().all():
                with threadpool_limits(limits=1):
                    frames.append(price(h, q, day, pair, caps))
        folder = dest / label
        folder.mkdir(exist_ok=True)
        pd.concat(frames).to_parquet(folder / "reconstructed.parquet")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["fit", "watch", "replay"])
    parser.add_argument("month", nargs="?")
    args = parser.parse_args()
    if args.action == "watch":
        watch()
    else:
        {"fit": fit, "replay": replay}[args.action](args.month)
