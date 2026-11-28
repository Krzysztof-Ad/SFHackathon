"""Register V5 and V5.2 cap5/cap10 on the same native book, then grade exact sealed 60 MW ladders."""

import argparse
import json
import time
import numpy as np
import pandas as pd
from candidate import db
from connection import connect
from frozen import DATA
from outer_rung import books
from v5 import OUT as V5, block, digest
from v52 import OUT, fit, load, predict
from v5_score import clear_many, strip

PAPER = OUT / "forward"
POLICIES = ["native", "base5", "v525", "base10", "v5210"]


def capture(client, cache):
    """Fit only past training snapshots, preserve current signed native quotes, and certify all five books before closing."""
    source = sorted((V5 / "forward").glob("20??-??-??.json"))[-1]
    r = json.loads(source.read_text())
    day = r["delivery_day"]
    d = pd.Timestamp(day, tz="UTC")
    deadline = pd.Timestamp(r["deadline"])
    now = pd.Timestamp.now(tz="UTC")
    dest = PAPER / f"{day}.json"
    reg = PAPER / "registration.json"
    if not reg.exists():
        start = d + pd.Timedelta(days=int(now >= deadline - pd.Timedelta(seconds=3)))
        reg.write_text(
            json.dumps(
                dict(
                    first=str(start.date()),
                    registered=str(now),
                    policies=POLICIES,
                    source_sha256=digest(__import__("pathlib").Path(__file__)),
                )
            )
        )
    first = json.loads(reg.read_text())["first"]
    for dt in pd.date_range(first, pd.Timestamp(day) - pd.Timedelta(days=1)):
        pp = PAPER / f"{dt.date()}.json"
        if not pp.exists():
            pp.write_text(json.dumps(dict(day=str(dt.date()), status="gap")))
    if day < first or dest.exists() or now >= deadline - pd.Timedelta(seconds=2):
        return
    pair = books(day, r)
    if pair is None:
        return
    q, orig = pair
    period = block(d)
    if period not in cache:
        fit(period)
        cache.clear()
        cache[period] = load(period)
    y = predict(d, *cache[period])
    base = q[["buy", "sell", "mw"]].rename(
        columns={"buy": "native_buy", "sell": "native_sell"}
    )
    for label, col, cap in [
        ("base5", "base", 5),
        ("v525", "v52", 5),
        ("base10", "base", 10),
        ("v5210", "v52", 10),
    ]:
        best = base.xs(0, level="rung")
        target = y.da + (y[col] / 0.45).clip(-35, 35)
        inc = (
            (target - (best.native_buy + best.native_sell) / 2).clip(-cap, cap).round(4)
        )
        for side in ["buy", "sell"]:
            base[label + "_" + side] = np.round(
                base["native_" + side].to_numpy() + np.repeat(inc.to_numpy(), 10), 4
            )
        if (
            base[label + "_buy"].min() < r["order_constraints"]["price_floor_eur_mwh"]
            or base[label + "_sell"].max() > r["order_constraints"]["price_cap_eur_mwh"]
        ):
            for side in ["buy", "sell"]:
                base[label + "_" + side] = base["native_" + side]
    fpath = PAPER / f"forecast-{day}.parquet"
    qpath = PAPER / f"levels-{day}.parquet"
    y.to_parquet(fpath)
    base.to_parquet(qpath)
    after = client.get_game_status()
    now = pd.Timestamp(after["server_time"])
    if (
        str(after["game"]["id"]) != r["game_id"]
        or str(after["current_round"]["id"]) != r["round_id"]
        or after["current_round"]["state"] != "open"
        or now >= deadline
    ):
        return
    with dest.open("x") as out:
        json.dump(
            dict(
                day=day,
                status="captured",
                game_id=r["game_id"],
                round_id=r["round_id"],
                gate=r["gate"],
                deadline=r["deadline"],
                server_after_book=str(now),
                forecast_sha256=digest(fpath),
                levels_sha256=digest(qpath),
                native_source_sha256=orig,
                original_v5_sha256=r["forecast_sha256"],
                model=json.loads(
                    (OUT / "fits" / str(period.date()) / "receipt.json").read_text()
                ),
            ),
            out,
        )
    print(day, now, flush=True)


def grade():
    """Score the independent registered prices against rerun-verified published clearing and gross fills."""
    out = []
    gaps = []
    with db() as conn:
        for fp in sorted(PAPER.glob("20??-??-??.json")):
            r = json.loads(fp.read_text())
            day = r["day"]
            if r["status"] != "captured":
                gaps.append(day)
                continue
            d = pd.Timestamp(day, tz="UTC")
            curve = DATA / f"curves-{day}-{(d+pd.Timedelta(days=1)).date()}.parquet"
            row = conn.execute(
                "select data from results where complete=1 and round_id=?",
                (r["round_id"],),
            ).fetchone()
            if not row or not curve.exists():
                continue
            a = json.loads(row[0])
            if a.get("voided_by"):
                continue
            qp = PAPER / f"levels-{day}.parquet"
            if digest(qp) != r["levels_sha256"] or pd.Timestamp(
                r["server_after_book"]
            ) >= pd.Timestamp(r["deadline"]):
                raise ValueError("Invalid signed forward book")
            q = pd.read_parquet(qp)
            market = pd.read_parquet(curve).groupby("delivery_utc")
            obs = pd.DataFrame(a["orders"])
            obs.index = pd.to_datetime(obs.delivery_utc, utc=True)
            for t, g in q.groupby(level=0):
                actual = obs.loc[[t]]
                rest = strip(market.get_group(t), actual)
                settle = actual.realised_price_eur_mwh.iloc[0]
                mw = g.mw.to_numpy()
                for pol in POLICIES:
                    p, b, s = clear_many(
                        *rest,
                        g[pol + "_buy"].to_numpy(),
                        mw,
                        g[pol + "_sell"].to_numpy(),
                        mw,
                    )
                    out.append((t, pol, (b - s) * (settle - p), b, s, p, settle))
    print("gaps", gaps)
    if out:
        f = pd.DataFrame(
            out, columns=["t", "policy", "cash", "buy", "sell", "price", "settle"]
        )
        f.to_parquet(OUT / "scores-forward.parquet")
        tab = f.pivot_table(
            index=f.t.dt.normalize(), columns="policy", values="cash", aggfunc="sum"
        )
        print(tab.round(2).to_string())
        print("totals", tab.sum().round(2).to_dict())


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["watch", "grade"])
    a = p.parse_args()
    PAPER.mkdir(parents=True, exist_ok=True, mode=0o700)
    if a.action == "grade":
        grade()
    else:
        cache = {}
        with connect(timeout=3, max_retries=0) as c:
            while True:
                try:
                    capture(c, cache)
                except Exception as e:
                    print(type(e).__name__, str(e), flush=True)
                time.sleep(0.6)
