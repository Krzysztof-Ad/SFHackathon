"""Withhold one or two nearest native sell rungs on forecast-positive products and attribute cash to avoided shorts."""

import argparse
import json

import numpy as np
import pandas as pd

from candidate import db
from frozen import DATA
from morning_limit import variants
from outer_rung import V5, books
from v5_score import clear_many, strip

OUT = DATA / "short-deferral"
COHORTS = [
    ("discovery", "2025-07-31", "2025-08-25"),
    ("check", "2025-08-26", "2025-09-09"),
    ("later", "2025-09-10", "2025-10-15"),
    ("subsequent", "2025-10-16", "2025-11-21"),
    ("all", "2025-07-31", "2025-11-21"),
]


def score():
    """Reinsert native, fair extra buy and same-gate sell/buy removals on released curves, holding settlement common."""
    results = []
    with db() as conn:
        for d in pd.date_range(COHORTS[0][1], COHORTS[-1][2], tz="UTC"):
            day = str(d.date())
            path = V5 / f"{day}.json"
            curve = DATA / f"curves-{day}-{(d+pd.Timedelta(days=1)).date()}.parquet"
            if not path.exists() or not curve.exists():
                continue
            r = json.loads(path.read_text())
            o = conn.execute(
                "select data from results where round_id=? and complete=1",
                (r["round_id"],),
            ).fetchone()
            if not o:
                continue
            off = json.loads(o[0])
            if off.get("voided_by"):
                continue
            ob = books(day, r)
            if ob is None:
                continue
            q = ob[0]
            pred = pd.read_parquet(V5 / f"forecast-{day}.parquet")
            obs = pd.DataFrame(off["orders"])
            obs.index = pd.to_datetime(obs.delivery_utc, utc=True)
            curves = pd.read_parquet(curve).groupby("delivery_utc")
            for t, g in q.groupby(level=0):
                a = obs.loc[[t]]
                settle = a.realised_price_eur_mwh.iloc[0]
                rest = strip(curves.get_group(t), a)
                b = g.buy.to_numpy()
                s = g.sell.to_numpy()
                mw = g.mw.to_numpy()
                p0, b0, s0 = clear_many(*rest, b, mw, s, mw)
                spread = settle - p0
                base = (b0 - s0) * spread
                y = pred.loc[t]
                sp = y.physical_spread
                profile = {
                    "morning": 6 <= t.hour <= 11 and sp > 5,
                    "all_positive": sp > 0,
                }
                prim = {}
                if sp > 0:
                    for n in (1, 2):
                        prim["sell" + str(n)] = clear_many(*rest, b, mw, s[n:], mw[n:])
                        prim["buy" + str(n)] = clear_many(*rest, b[n:], mw[n:], s, mw)
                if profile["morning"]:
                    bb, ss = variants(
                        t,
                        g,
                        y.da,
                        sp,
                        r["order_constraints"]["price_cap_eur_mwh"],
                        r["order_constraints"]["price_floor_eur_mwh"],
                    )["limited"]
                    prim["fair_extra_buy"] = clear_many(*rest, bb, mw, ss, mw)
                for gate, on in profile.items():
                    methods = ["sell1", "sell2", "buy1", "buy2"]
                    if gate == "morning":
                        methods.append("fair_extra_buy")
                    for method in methods:
                        price, bf, sf = prim[method] if on else (p0, b0, s0)
                        net = bf - sf
                        diff = net - (b0 - s0)
                        cash = net * (settle - price)
                        sell_edge = (s0 - sf) * spread
                        buy_edge = (bf - b0) * spread
                        impact = net * (p0 - price)
                        if abs(cash - base - sell_edge - buy_edge - impact) > 1e-5:
                            raise ValueError("Fill attribution failed")
                        results.append(
                            (
                                t,
                                gate,
                                method,
                                on,
                                sp,
                                base,
                                cash,
                                b0,
                                s0,
                                bf,
                                sf,
                                spread,
                                price - p0,
                                diff,
                                sell_edge,
                                buy_edge,
                                impact,
                            )
                        )
    f = pd.DataFrame(
        results,
        columns=[
            "t",
            "gate",
            "method",
            "eligible",
            "physical_spread",
            "native",
            "cash",
            "native_buy",
            "native_sell",
            "buy",
            "sell",
            "spread",
            "clear_move",
            "delta_net",
            "sell_edge",
            "buy_edge",
            "impact",
        ],
    )
    f["edge"] = f.cash - f.native
    f.to_parquet(OUT / "hourly.parquet")
    return f


def report(f):
    """Show date-segmented uplift, exposure sensitivities, avoided losses, sacrificed profits and repricing."""
    entries = []
    for block, lo, hi in COHORTS:
        sub = f[
            (f.t >= pd.Timestamp(lo, tz="UTC"))
            & (f.t < pd.Timestamp(hi, tz="UTC") + pd.Timedelta(days=1))
        ]
        for (gate, method), g in sub.groupby(["gate", "method"]):
            day = g.groupby(g.t.dt.normalize())
            dn = day.native.sum()
            dd = day.edge.sum()
            gross = g.delta_net.abs().sum()
            entries.append(
                dict(
                    block=block,
                    gate=gate,
                    method=method,
                    days=len(dd),
                    hours=g.eligible.sum(),
                    changed=(g.delta_net.abs() > 0.001).sum(),
                    gain=dd.sum(),
                    less_best=dd.sum() - dd.max(),
                    wins=(dd > 0.005).sum(),
                    losses=(dd < -0.005).sum(),
                    daily_median=dd.median(),
                    worst_native=dn.min(),
                    worst_policy=day.cash.sum().min(),
                    worst_edge=dd.min(),
                    net_mwh=gross,
                    avoided_short_losses=g.sell_edge.clip(lower=0).sum(),
                    foregone_short_profit=-g.sell_edge.clip(upper=0).sum(),
                    buy_edge=g.buy_edge.sum(),
                    entry_impact=g.impact.sum(),
                    stress5=dd.sum() - 5 * gross,
                    stress15=dd.sum() - 15 * gross,
                    feedback1=dd.sum() - (g.delta_net * (g.buy - g.sell) / 6).sum(),
                )
            )
    z = pd.DataFrame(entries)
    z.to_parquet(OUT / "summary.parquet")
    print(
        z[
            [
                "block",
                "gate",
                "method",
                "days",
                "hours",
                "changed",
                "gain",
                "less_best",
                "wins",
                "losses",
                "net_mwh",
                "stress5",
                "avoided_short_losses",
                "foregone_short_profit",
                "buy_edge",
                "entry_impact",
            ]
        ]
        .round(1)
        .to_string(index=False)
    )


if __name__ == "__main__":
    OUT.mkdir(mode=0o700, parents=True, exist_ok=True)
    report(score())
