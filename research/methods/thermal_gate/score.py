"""Reinsert submitted books on released curves, then re-clear pinned V3 limits and candidate at equal MW."""

import json
import numpy as np
import pandas as pd
from candidate import ROOT, STATE, db
from auction import clear_book
import argparse
import hashlib


def score():
    ap = argparse.ArgumentParser()
    ap.add_argument("--forward", action="store_true")
    ap.add_argument(
        "--cap",
        type=int,
        choices=[1, 20],
        default=20,
        help="Common offered MW on each hourly side",
    )
    a = ap.parse_args()
    files = (
        list(ROOT.glob("forward-*.parquet"))
        if a.forward
        else [ROOT / "reconstructed.parquet"]
    )
    frames = []
    for path in sorted(files):
        if a.forward:
            receipt_path = path.with_suffix(".json")
            if not receipt_path.exists():
                continue
            receipt = json.loads(receipt_path.read_text())
            if hashlib.sha256(path.read_bytes()).hexdigest() != receipt[
                "price_sha256"
            ] or pd.Timestamp(receipt["server_after_book"]) >= pd.Timestamp(
                receipt["deadline"]
            ):
                raise ValueError(f"Invalid prospective receipt for {path.name}")
        frames.append(pd.read_parquet(path))
    if not frames:
        print("No completed paper captures")
        return
    f = pd.concat(frames)
    if not a.forward and (ROOT / "physical-reconstructed.parquet").exists():
        f = f.join(
            pd.read_parquet(ROOT / "physical-reconstructed.parquet")[
                ["phys_buy", "phys_sell", "sp2"]
            ]
        )
    with db() as c:
        own = pd.DataFrame(
            [
                dict(order, source_round=result["round_id"])
                for (raw,) in c.execute("select data from results where complete=1")
                for result in [json.loads(raw)]
                for order in result["orders"]
            ]
        )
    own["time"] = pd.to_datetime(own.delivery_utc, utc=True)
    # A mixed probe preserves only some V3 hours. Reconstruct both policies
    # from the full-round V3 shadow, never the mixed submitted order limits.
    small_rounds = set(own.loc[own.volume_mw.ne(20), "source_round"])
    mixed_rounds = set(
        own.groupby("source_round").volume_mw.nunique().loc[lambda z: z > 1].index
    )
    shadows = {}
    for path in STATE.glob("trials/*/*.json"):
        receipt = json.loads(path.read_text())
        rid = receipt.get("round_id")
        if rid not in small_rounds:
            continue
        if rid in mixed_rounds:
            orders = receipt.get("full_v3", [])
        else:
            orders = receipt.get("full_v3", receipt.get("orders", []))
        levels = {
            (pd.Timestamp(o["delivery_utc"]), o["side"]): o["price_eur_mwh"]
            for o in orders
        }
        if len(orders) == len(levels) == 48:
            shadows[rid] = levels
    curves = {}
    for path in ROOT.glob("curves-*.parquet"):
        curve = pd.read_parquet(path)
        for t, g in curve.groupby("delivery_utc"):
            curves[t] = g
    rows = []
    for t, g in own[own.time.isin(f.index)].groupby("time"):
        actual = g.set_index("side")
        b, s = actual.loc["buy"], actual.loc["sell"]
        da = b.day_ahead_price_eur_mwh
        settle = b.realised_price_eur_mwh
        inc = (b.price_eur_mwh, s.price_eur_mwh)
        if b.source_round in small_rounds:
            shadow = shadows.get(b.source_round)
            if shadow is None or (t, "buy") not in shadow or (t, "sell") not in shadow:
                continue
            inc = shadow[t, "buy"], shadow[t, "sell"]
        cand = f.loc[t]
        pnl0 = actual.pnl_eur.sum()
        left = None
        if t in curves:
            c = curves[t]
            p, supply, demand = (
                c[["price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"]]
                .to_numpy()
                .T
            )
            p, first, count = np.unique(p, return_index=True, return_counts=True)
            supply, demand = supply[first + count - 1], demand[first]
            if abs(clear_book(p, supply, demand, 0, 0, 0, 0)[0] - da) > 0.001:
                raise ValueError(("published", t))
            demand = demand - b.volume_mw * (p <= b.price_eur_mwh)
            supply = supply - s.volume_mw * (p >= s.price_eur_mwh)
            if (
                min(
                    supply.min(),
                    demand.min(),
                    np.diff(supply).min(),
                    (-np.diff(demand)).min(),
                )
                < -0.002
            ):
                raise ValueError(("subtraction", t))
            keep = (np.diff(supply, prepend=0) > 0.0005) | (
                -np.diff(demand, append=0) > 0.0005
            )
            grid = (p[keep], supply[keep], demand[keep])
            check, bf, sf = clear_book(
                *grid, b.price_eur_mwh, b.volume_mw, s.price_eur_mwh, s.volume_mw
            )
            if (
                max(abs(check - da), abs(bf - b.filled_mw), abs(sf - s.filled_mw))
                > 0.002
            ):
                raise ValueError(
                    ("reinserted", t, check, da, bf, b.filled_mw, sf, s.filled_mw)
                )
            left = grid
        half = (cand.sell_limit - cand.buy_limit) / 2
        rawcenter = cand.da + np.clip(2 * cand.sp4, -35, 35)
        books = [
            ("v3", inc),
            ("thermal", (cand.buy_limit, cand.sell_limit)),
            ("no_trail", (round(rawcenter - half, 4), round(rawcenter + half, 4))),
        ]
        if pd.notna(cand.get("phys_buy", np.nan)):
            books.append(("physical", (cand.phys_buy, cand.phys_sell)))
        for name, (bid, ask) in books:
            for method in ["marks", "curves"]:
                if method == "curves":
                    if left is None:
                        continue
                    entry, buy, sell = clear_book(*left, bid, a.cap, ask, a.cap)
                else:
                    entry, buy, sell = da, a.cap * int(bid > da), a.cap * int(ask < da)
                qty = buy - sell
                rows.append(
                    dict(
                        t=t,
                        method=method,
                        name=name,
                        pnl=qty * (settle - entry),
                        mwh=abs(qty),
                        pnl0=pnl0,
                        sp=settle - da,
                        da=da,
                        official_v3=(b.source_round not in small_rounds),
                        da4=cand.da4,
                        da2=cand.da,
                        s0=cand.sp4,
                        s1=cand.spmix,
                    )
                )
    x = pd.DataFrame(rows)
    if x.empty:
        print("No scored releases")
        return
    for lo, hi in [
        ("2025-04-12", "2025-05-07"),
        ("2025-05-07", "2099"),
        ("2025-04-12", "2099"),
    ]:
        y = x[(x.t >= lo) & (x.t < hi)]
        if y.empty:
            continue
        print(lo, hi, y.t.min(), y.t.max())
        for (method, k), g in y.groupby(["method", "name"]):
            day = g.groupby(g.t.dt.date).pnl.sum()
            print(
                method,
                k,
                "hours",
                len(g),
                "days",
                len(day),
                "pnl",
                round(g.pnl.sum(), 2),
                "cost5",
                round(g.pnl.sum() - 5 * g.mwh.sum(), 2),
                "cost15",
                round(g.pnl.sum() - 15 * g.mwh.sum(), 2),
                "worst",
                round(day.min(), 2),
                "positive",
                int((day > 0).sum()),
                "MWh",
                round(g.mwh.sum(), 1),
            )
        daily = y[y.method == "curves"].pivot_table(
            index=y[y.method == "curves"].t.dt.date,
            columns="name",
            values="pnl",
            aggfunc="sum",
        )
        for key in ("thermal", "physical", "no_trail"):
            if key not in daily:
                continue
            paired = daily[["v3", key]].dropna()
            delta = paired[key] - paired.v3
            first, second = np.array_split(delta.to_numpy(), 2)
            print(
                "paired",
                key,
                "vs V3",
                round(paired[key].sum(), 2),
                round(paired.v3.sum(), 2),
                "delta",
                round(delta.sum(), 2),
                "wins",
                int((delta > 0.01).sum()),
                "ties",
                int((delta.abs() <= 0.01).sum()),
                "days",
                len(paired),
                "halves",
                round(first.sum(), 2),
                round(second.sum(), 2),
            )
        g = y[(y.method == "marks") & (y.name == "thermal")]
        print(
            "mae DA V4 and candidate",
            round((g.da - g.da4).abs().mean(), 3),
            round((g.da - g.da2).abs().mean(), 3),
            "corr spread V4 and trail",
            round(g.sp.corr(g.s0), 3),
            round(g.sp.corr(g.s1), 3),
        )
    subset = "forward" if a.forward else "history"
    suffix = "" if a.cap == 20 else "-1mw"
    x.to_parquet(ROOT / f"scores-{subset}{suffix}.parquet")


if __name__ == "__main__":
    score()
