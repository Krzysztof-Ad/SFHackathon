"""Capture and score the registered PV downside/floor switch against native and capped V3 ladders."""

import argparse
import hashlib
import json
import time

import numpy as np
import pandas as pd

from candidate import db, v
from capped_center import OUT as CAP5
from connection import connect
from dose import prices, V5
from frozen import DATA
from solar_tail import OUT, forecast, load, panel
from v5_score import clear_many, strip

PAPER = OUT / "forward"
FIRST = "2025-10-15"
MODEL = "bc42f10c479f3a11e9a5e0edaa7c5decfc912b360e250145f78af7074b507ca7"


def capture(client, model):
    """Create a bound and dated three-way price comparison using the predeadline original €5 and native books."""
    source = sorted(V5.glob("20??-??-??.json"))[-1]
    r = json.loads(source.read_text())
    day = r["delivery_day"]
    d = pd.Timestamp(day, tz="UTC")
    deadline = pd.Timestamp(r["deadline"])
    if day < FIRST:
        return
    for date in pd.date_range(FIRST, pd.Timestamp(day) - pd.Timedelta(days=1)):
        p = PAPER / f"{date.date()}.json"
        if not p.exists():
            p.write_text(json.dumps(dict(day=str(date.date()), status="gap")))
    dest = PAPER / f"{day}.json"
    if dest.exists() or pd.Timestamp.now(tz="UTC") >= deadline - pd.Timedelta(
        seconds=1
    ):
        return
    if not (CAP5 / f"{day}.json").exists():
        return
    from_dose = prices(day, r, True)
    if from_dose is None:
        return
    q, anchor = from_dose
    gate_path = DATA / "gate-inputs" / f"hourly-{day}.parquet"
    g = pd.read_parquet(gate_path)
    g.loc[g.index >= d - pd.Timedelta(hours=12), ["solar_mw", v.SETTLE]] = np.nan
    p = panel(g)
    sig = forecast(p[p.index.normalize() == d], model)
    pred = pd.read_parquet(V5 / f"forecast-{day}.parquet")
    q = q[["native_buy", "native_sell", "cap5_buy", "cap5_sell", "mw"]].copy()
    q["switch_buy"] = q.cap5_buy
    q["switch_sell"] = q.cap5_sell
    q["flag"] = False
    for t, row in sig.iterrows():
        if row.high_downside and row.util <= 0.185:
            q.loc[t, "flag"] = True
            midpoint = (q.loc[(t, 0), "native_buy"] + q.loc[(t, 0), "native_sell"]) / 2
            change = np.round(
                np.clip(
                    pred.loc[t, "da"]
                    + np.clip(row.direct_tail / 0.45, -35, 35)
                    - midpoint,
                    -5,
                    5,
                ),
                4,
            )
            for k in ["buy", "sell"]:
                q.loc[t, "switch_" + k] = np.round(
                    q.loc[t, "native_" + k].to_numpy() + change, 4
                )
    path = PAPER / f"orders-{day}.parquet"
    q.to_parquet(path)
    after = client.get_game_status()
    now = pd.Timestamp(after["server_time"])
    if (
        str(after["game"]["id"]) != r["game_id"]
        or str(after["current_round"]["id"]) != r["round_id"]
        or after["current_round"]["state"] != "open"
        or now >= deadline
    ):
        return
    with dest.open("x") as fp:
        json.dump(
            dict(
                day=day,
                status="captured",
                round_id=r["round_id"],
                game_id=r["game_id"],
                gate=r["gate"],
                deadline=r["deadline"],
                server_after_book=str(now),
                model_sha256=MODEL,
                forecast_sha256=r["forecast_sha256"],
                gate_inputs_sha256=hashlib.sha256(gate_path.read_bytes()).hexdigest(),
                orders_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                anchor_sha256=anchor,
                flag_hours=int(q.flag.sum() / 10),
            ),
            fp,
        )
    print(day, int(q.flag.sum() / 10), now, flush=True)


def grade():
    """Replay each signed 60 MW book on the same validated residual supply and demand and original settlement."""
    out = []
    gaps = []
    with db() as conn:
        for s in sorted(PAPER.glob("20??-??-??.json")):
            r = json.loads(s.read_text())
            if r["status"] != "captured":
                gaps.append(r["day"])
                continue
            day = r["day"]
            d = pd.Timestamp(day, tz="UTC")
            curve = DATA / f"curves-{day}-{(d+pd.Timedelta(days=1)).date()}.parquet"
            row = conn.execute(
                "select data from results where complete=1 and round_id=?",
                (r["round_id"],),
            ).fetchone()
            if not row or not curve.exists():
                continue
            off = json.loads(row[0])
            path = PAPER / f"orders-{day}.parquet"
            if off.get("voided_by"):
                continue
            if hashlib.sha256(path.read_bytes()).hexdigest() != r[
                "orders_sha256"
            ] or pd.Timestamp(r["server_after_book"]) >= pd.Timestamp(r["deadline"]):
                raise ValueError("Invalid preregistered switch")
            q = pd.read_parquet(path)
            market = pd.read_parquet(curve).groupby("delivery_utc")
            obs = pd.DataFrame(off["orders"])
            obs.index = pd.to_datetime(obs.delivery_utc, utc=True)
            for t, levels in q.groupby(level=0):
                a = obs.loc[[t]]
                settle = a.realised_price_eur_mwh.iloc[0]
                rest = strip(market.get_group(t), a)
                vol = levels.mw.to_numpy()
                for name in ["native", "cap5", "switch"]:
                    clear, b, s = clear_many(
                        *rest,
                        levels[name + "_buy"].to_numpy(),
                        vol,
                        levels[name + "_sell"].to_numpy(),
                        vol,
                    )
                    out.append(
                        (
                            t,
                            name,
                            (b - s) * (settle - clear),
                            b + s,
                            levels.flag.iloc[0],
                        )
                    )
    print("gaps", gaps)
    if not out:
        return
    f = pd.DataFrame(out, columns=["t", "policy", "cash", "mwh", "flag"])
    f.to_parquet(OUT / "scored-forward.parquet")
    d = f.pivot_table(
        index=f.t.dt.normalize(), columns="policy", values="cash", aggfunc="sum"
    )
    print(d.round(2))
    print(
        "flagged hours",
        f.loc[f.policy == "switch", "flag"].sum(),
        "increment",
        d.switch.sum() - d.cap5.sum(),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["watch", "grade"])
    a = p.parse_args()
    PAPER.mkdir(parents=True, exist_ok=True, mode=0o700)
    if a.action == "grade":
        grade()
    else:
        reg = json.loads((OUT / "registration.json").read_text())
        if (
            reg["first_day"] != FIRST
            or reg["model_sha256"] != MODEL
            or hashlib.sha256((OUT / "fit.pkl").read_bytes()).hexdigest() != MODEL
        ):
            raise ValueError("Incorrect frozen fit or registration")
        model = load()
        with connect(timeout=3, max_retries=0) as c:
            while True:
                try:
                    capture(c, model)
                except Exception as ex:
                    print(type(ex).__name__, str(ex), flush=True)
                time.sleep(0.5)
