"""Evaluate the preregistered PV-aware morning bid and matched no-cross reverse control on native V3 prices."""

import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
from candidate import db
from frozen import DATA
from outer_rung import books, OUT as TRIPLES, V5, FIRST, LAST
from v5_score import clear_many, strip

OUT = DATA / "morning-limit"


def variants(t, g, da, sp, cap, floor):
    """Replace only the outer eligible 6 MW order. Integer ticks enforce a strict gap to the opposite best limit."""
    b = g.buy.to_numpy()
    s = g.sell.to_numpy()
    sets = {
        k: (b, s)
        for k in [
            "native",
            "limited",
            "reverse",
            "morning_market_buy",
            "morning_market_sell",
        ]
    }
    if not 6 <= t.hour <= 11:
        return sets
    bb = b.copy()
    bb[-1] = cap
    ss = s.copy()
    ss[-1] = floor
    sets["morning_market_buy"] = (bb, s)
    sets["morning_market_sell"] = (b, ss)
    if sp <= 5:
        return sets
    buy_ticks = np.rint(b * 10000).astype(int)
    sell_ticks = np.rint(s * 10000).astype(int)
    old = buy_ticks[-1]
    new = max(
        old,
        min(
            int(np.rint((da + sp - 5) * 10000)),
            sell_ticks[0] - 1,
            int(round(cap * 10000)),
        ),
    )
    delta = new - old
    bb = b.copy()
    bb[-1] = new / 10000
    ss = s.copy()
    ss[-1] = (
        max(sell_ticks[-1] - delta, buy_ticks[0] + 1, int(round(floor * 10000))) / 10000
    )
    if bb.max() >= s.min() or ss.min() <= b.max():
        raise ValueError("Crossing limited book")
    sets["limited"] = (bb, s)
    sets["reverse"] = (b, ss)
    return sets


def grade(prospective):
    """Grade the frozen gate rule while preserving every native volume and the rest of the 480-row daily book."""
    start, end = (FIRST, LAST) if prospective else ("2025-07-31", "2025-10-15")
    reg = json.loads((OUT / "registration.json").read_text())
    rows = []
    with db() as c:
        for d in pd.date_range(start, end, tz="UTC"):
            day = str(d.date())
            curve = DATA / f"curves-{day}-{(d+pd.Timedelta(days=1)).date()}.parquet"
            receipt = V5 / f"{day}.json"
            if not curve.exists() or not receipt.exists():
                continue
            r = json.loads(receipt.read_text())
            f = V5 / f"forecast-{day}.parquet"
            if hashlib.sha256(f.read_bytes()).hexdigest() != r["forecast_sha256"]:
                raise ValueError("V5 forecast changed")
            forecast = pd.read_parquet(f, columns=["da", "physical_spread"])
            o = c.execute(
                "select data from results where round_id=? and complete=1",
                (r["round_id"],),
            ).fetchone()
            if not o:
                continue
            off = json.loads(o[0])
            if off.get("voided_by"):
                continue
            if prospective:
                p = TRIPLES / f"{day}.json"
                if not p.exists():
                    continue
                stamp = json.loads(p.read_text())
                path = TRIPLES / f"levels-{day}.parquet"
                if stamp["status"] != "captured":
                    continue
                if (
                    stamp["round_id"] != r["round_id"]
                    or stamp["forecast_sha256"] != r["forecast_sha256"]
                    or hashlib.sha256(path.read_bytes()).hexdigest()
                    != stamp["levels_sha256"]
                    or not pd.Timestamp(reg["registered"])
                    < pd.Timestamp(stamp["server_after_book"])
                    < pd.Timestamp(r["deadline"])
                ):
                    raise ValueError("Invalid sealed input")
                q = pd.read_parquet(path)
            else:
                obj = books(day, r)
                if obj is None:
                    continue
                q = obj[0]
            actual = pd.DataFrame(off["orders"])
            actual.index = pd.to_datetime(actual.delivery_utc, utc=True)
            curves = pd.read_parquet(curve).groupby("delivery_utc")
            for t, g in q.groupby(level=0):
                a = actual.loc[[t]]
                rest = strip(curves.get_group(t), a)
                vol = g.mw.to_numpy()
                sp = forecast.loc[t, "physical_spread"]
                settle = a.realised_price_eur_mwh.iloc[0]
                bounds = r["order_constraints"]
                sets = variants(
                    t,
                    g,
                    forecast.loc[t, "da"],
                    sp,
                    bounds["price_cap_eur_mwh"],
                    bounds["price_floor_eur_mwh"],
                )
                for name, (buy, sell) in sets.items():
                    price, b, s = clear_many(*rest, buy, vol, sell, vol)
                    cash = (b - s) * (settle - price)
                    net = b - s
                    if name == "native":
                        cp = price
                        cx = net
                        cc = cash
                    rows.append(
                        (
                            t,
                            name,
                            cash,
                            cash - cc,
                            b,
                            s,
                            net - cx,
                            net * (cp - price),
                            price - cp,
                            sp,
                            6 <= t.hour <= 11 and sp > 5,
                            float(buy[-1] - g.buy.iloc[-1]),
                            float(g.sell.iloc[-1] - sell[-1]),
                        )
                    )
    if not rows:
        print("No released signed cohort")
        return
    z = pd.DataFrame(
        rows,
        columns=[
            "t",
            "name",
            "cash",
            "gain",
            "buy",
            "sell",
            "delta_net",
            "impact",
            "price_move",
            "sp",
            "eligible",
            "buy_shift",
            "sell_shift",
        ],
    )
    mode = "prospective" if prospective else "reconstructed"
    z.to_parquet(OUT / f"scored-{mode}.parquet")
    blocks = (
        [("forward", FIRST, LAST)]
        if prospective
        else [
            ("discovery", "2025-07-31", "2025-08-25"),
            ("check", "2025-08-26", "2025-09-09"),
            ("later", "2025-09-10", "2025-10-15"),
            ("october", "2025-10-01", "2025-10-15"),
            ("combined", "2025-07-31", "2025-10-15"),
        ]
    )
    report = []
    for block, left, right in blocks:
        a = z[
            (z.t >= pd.Timestamp(left, tz="UTC"))
            & (z.t < pd.Timestamp(right, tz="UTC") + pd.Timedelta(days=1))
        ]
        for n, g in a.groupby("name"):
            d = g.groupby(g.t.dt.normalize())
            e = d.gain.sum()
            cash = d.cash.sum()
            mwh = g.delta_net.abs().sum()
            report.append(
                dict(
                    block=block,
                    name=n,
                    days=len(d),
                    cash=cash.sum(),
                    gain=e.sum(),
                    ex_best=e.sum() - e.max(),
                    winning=(e > 0.005).sum(),
                    losing=(e < -0.005).sum(),
                    eligible=g.eligible.sum(),
                    changed_rows=((g.buy_shift + g.sell_shift) > 0.00001).sum(),
                    changed_fills=(g.delta_net.abs() > 0.001).sum(),
                    delta_mwh=mwh,
                    worst_cash=cash.min(),
                    worst_edge=e.min(),
                    impact=g.impact.sum(),
                    stress5=e.sum() - 5 * mwh,
                    stress15=e.sum() - 15 * mwh,
                    both=((g.buy > 0.001) & (g.sell > 0.001)).sum(),
                )
            )
    out = pd.DataFrame(report)
    out.to_parquet(OUT / f"summary-{mode}.parquet")
    print(out.round(2).to_string(index=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["grade", "replay"])
    a = p.parse_args()
    grade(a.action == "grade")
