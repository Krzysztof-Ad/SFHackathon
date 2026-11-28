"""Compare 60 MW native, ±5 and ±7.50 EUR/MWh V5 translations on the identical ladder and gate forecast."""

import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import time
import numpy as np
import pandas as pd

from capped_center import OUT as CAP5, NATIVE
from connection import connect
from candidate import db
from frozen import DATA
from native_shadow import native_arrays, trial_shadow
from v5_score import clear_many, strip

OUT = Path.home() / ".local/state/sfhackathon/research/v5-native-dose"
V5 = DATA / "v5/forward"
SPECS = "Translate original prices by round(clip(DA+clip(physical_spread/.45,-35,35)-native inside midpoint,-cap,cap),4); cap=0,5,7.5; unchanged native size and widths."
SOURCE = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def prices(day, rx, prospective):
    """Recover a registered native book, verify its forecast, and compute both uniform hourly translations."""
    forecast = V5 / f"forecast-{day}.parquet"
    raw = forecast.read_bytes()
    if hashlib.sha256(raw).hexdigest() != rx["forecast_sha256"] or pd.Timestamp(
        rx["server_after_book"]
    ) >= pd.Timestamp(rx["deadline"]):
        raise ValueError("Invalid forecast receipt")
    if rx["order_constraints"]["max_buy_mw_per_product"] != 60:
        return
    df = pd.read_parquet(BytesIO(raw))
    path = CAP5 / f"{day}.json"
    initial = None
    if path.exists():
        signed = json.loads(path.read_text())
        if signed["status"] != "captured":
            return
        if (
            signed["round_id"] != rx["round_id"]
            or signed["forecast"]["forecast_sha256"] != rx["forecast_sha256"]
        ):
            raise ValueError("Capped and V5 receipts are from different forecasts")
        origin = CAP5 / f"orders-{day}.json"
        payload = origin.read_bytes()
        if hashlib.sha256(payload).hexdigest() != signed["book_sha256"]:
            raise ValueError("Original capped book digest changed")
        all_orders = json.loads(payload)
        native = all_orders["full_v3"]
        initial = native_arrays(all_orders["orders"], df.index)
    elif prospective:
        return
    else:
        origin = NATIVE / f"ladders-{day}.json"
        if not origin.exists():
            return
        baseline = json.loads(origin.read_text())
        if baseline["round_id"] != rx["round_id"] or pd.Timestamp(
            baseline["server_verified_at"]
        ) >= pd.Timestamp(rx["deadline"]):
            raise ValueError("Native and forecast receipts differ")
        native = (
            trial_shadow(
                rx["round_id"],
                baseline["incumbent_acceptance"]["accepted_at"],
                rx["deadline"],
            )
            or baseline["full_v3"]
        )
    buy, sell, size = native_arrays(native, df.index)
    assert np.all(size == 6)
    discrepancy = (df.da + (df.physical_spread / 0.45).clip(-35, 35)).to_numpy() - (
        buy[:, 0] + sell[:, 0]
    ) / 2
    idx = pd.MultiIndex.from_product([df.index, range(10)], names=["t", "rung"])
    q = pd.DataFrame(
        dict(native_buy=buy.ravel(), native_sell=sell.ravel(), mw=size.ravel()),
        index=idx,
    )
    caps = rx["order_constraints"]
    for cap, label in [(5, "cap5"), (7.5, "cap75")]:
        shift = np.round(np.clip(discrepancy, -cap, cap), 4)[:, None]
        b, s = np.round(buy + shift, 4), np.round(sell + shift, 4)
        if b.min() < caps["price_floor_eur_mwh"] or s.max() > caps["price_cap_eur_mwh"]:
            b, s = buy, sell
        q[label + "_buy"], q[label + "_sell"] = b.ravel(), s.ravel()
        if (
            initial is not None
            and label == "cap5"
            and (not np.array_equal(initial[0], b) or not np.array_equal(initial[1], s))
        ):
            raise ValueError("Cap5 anchor differs from pre-registered standalone book")
    return q, hashlib.sha256(origin.read_bytes()).hexdigest()


def capture(client):
    """Seal all three books before requesting a status receipt; record elapsed delivery dates as gaps."""
    origin = sorted(V5.glob("20??-??-??.json"))[-1]
    rx = json.loads(origin.read_text())
    day = rx["delivery_day"]
    deadline = pd.Timestamp(rx["deadline"])
    now = pd.Timestamp.now(tz="UTC")
    reg = OUT / "registration.json"
    if not reg.exists():
        first = pd.Timestamp(day) + pd.Timedelta(
            days=int(now >= deadline - pd.Timedelta(seconds=2))
        )
        reg.write_text(
            json.dumps(
                dict(
                    first_day=str(first.date()),
                    registered=str(now),
                    policy=SPECS,
                    source_sha256=SOURCE,
                )
            )
        )
    start = json.loads(reg.read_text())["first_day"]
    for date in pd.date_range(start, pd.Timestamp(day) - pd.Timedelta(days=1)):
        gap = OUT / f"{date.date()}.json"
        if not gap.exists():
            gap.write_text(
                json.dumps(
                    dict(
                        day=str(date.date()),
                        status="gap",
                        reason="No signed triple before deadline",
                    )
                )
            )
    dest = OUT / f"{day}.json"
    if day < start or dest.exists() or now >= deadline - pd.Timedelta(seconds=2):
        return
    obj = prices(day, rx, True)
    if obj is None:
        return
    q, orig = obj
    path = OUT / f"orders-{day}.parquet"
    q.to_parquet(path)
    status = client.get_game_status()
    t = pd.Timestamp(status["server_time"])
    if (
        str(status["current_round"]["id"]) != rx["round_id"]
        or str(status["game"]["id"]) != rx["game_id"]
        or status["current_round"]["state"] != "open"
        or t >= deadline
    ):
        return
    with dest.open("x") as fp:
        json.dump(
            dict(
                day=day,
                status="captured",
                round_id=rx["round_id"],
                game_id=rx["game_id"],
                deadline=rx["deadline"],
                gate=rx["gate"],
                server_after_book=str(t),
                orders_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                forecast_sha256=rx["forecast_sha256"],
                source_sha256=SOURCE,
                anchor_sha256=orig,
            ),
            fp,
            indent=2,
        )
    print(day, t, flush=True)


def grade(start, end, prospective):
    """Hold settlement common and reinsert native, cap5, and cap7.50 after removing the official order rows."""
    rows = []
    with db() as conn:
        for date in pd.date_range(start, end, tz="UTC"):
            day = str(date.date())
            next_day = (date + pd.Timedelta(days=1)).date()
            curve = DATA / f"curves-{day}-{next_day}.parquet"
            fp = V5 / f"{day}.json"
            if not fp.exists() or not curve.exists():
                continue
            rx = json.loads(fp.read_text())
            rid = rx["round_id"]
            res = conn.execute(
                "select data from results where round_id=? and complete=1", (rid,)
            ).fetchone()
            if not res:
                continue
            off = json.loads(res[0])
            if off.get("voided_by"):
                continue
            if prospective:
                rp = OUT / f"{day}.json"
                path = OUT / f"orders-{day}.parquet"
                if not rp.exists():
                    continue
                r = json.loads(rp.read_text())
                if r["status"] != "captured":
                    continue
                if (
                    r["round_id"] != rid
                    or pd.Timestamp(r["server_after_book"])
                    >= pd.Timestamp(rx["deadline"])
                    or hashlib.sha256(path.read_bytes()).hexdigest()
                    != r["orders_sha256"]
                ):
                    raise ValueError("Invalid triple")
                q = pd.read_parquet(path)
            else:
                obj = prices(day, rx, False)
                if obj is None:
                    continue
                q = obj[0]
            market = pd.read_parquet(curve).groupby("delivery_utc")
            a = pd.DataFrame(off["orders"])
            a.index = pd.to_datetime(a.delivery_utc, utc=True)
            for t, levels in q.groupby(level=0):
                actual = a.loc[[t]]
                settle = actual.realised_price_eur_mwh.iloc[0]
                rest = strip(market.get_group(t), actual)
                for name in ["native", "cap5", "cap75"]:
                    vol = levels.mw.to_numpy()
                    p, b, s = clear_many(
                        *rest,
                        levels[name + "_buy"].to_numpy(),
                        vol,
                        levels[name + "_sell"].to_numpy(),
                        vol,
                    )
                    rows.append(
                        (t, name, (b - s) * (settle - p), b + s, b - s, p, settle)
                    )
    if not rows:
        print("No released signed triple")
        return
    f = pd.DataFrame(
        rows, columns=["t", "policy", "cash", "gross_mwh", "net_mwh", "clear", "settle"]
    )
    suffix = "prospective" if prospective else "reconstructed"
    f.to_parquet(OUT / f"score-{suffix}.parquet")
    daily = f.pivot_table(
        index=f.t.dt.normalize(), columns="policy", values="cash", aggfunc="sum"
    )
    for label, base in [("cap5", "native"), ("cap75", "native"), ("cap75", "cap5")]:
        d = daily[label] - daily[base]
        h = (len(d) + 1) // 2
        print(
            label,
            base,
            len(d),
            d.index.min().date(),
            d.index.max().date(),
            "gain, early, late, minus best, median, wins, worst-relative, worst actual, stress5",
            np.round(
                [
                    d.sum(),
                    d.iloc[:h].sum(),
                    d.iloc[h:].sum(),
                    d.sum() - d.max(),
                    d.median(),
                    (d > 0).sum(),
                    d.min(),
                    daily[label].min(),
                    d.sum()
                    - 5
                    * (
                        f[f.policy == label].gross_mwh.sum()
                        - f[f.policy == base].gross_mwh.sum()
                    ),
                ],
                2,
            ),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["watch", "replay", "grade"])
    p.add_argument("--start", default="2025-07-31")
    p.add_argument("--end", default="2026-01-01")
    a = p.parse_args()
    OUT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if a.action == "watch":
        with connect(timeout=3, max_retries=0) as c:
            while True:
                try:
                    capture(c)
                except Exception as e:
                    print(type(e).__name__, str(e), flush=True)
                time.sleep(0.6)
    else:
        grade(a.start, a.end, a.action == "grade")
