"""Replay dataset that also covers profile-era and 180 MW rounds, plus the live rule as a book builder.

Build:  python harness2.py build          (writes dataset2.pkl; does not touch dataset.pkl)
Grade:  python harness2.py grade [FIRST_DAY]   (native vs live rule vs variants on days from FIRST_DAY)

For books accepted under a ladder profile, the V3 center is recovered as best buy + smallest buy offset
- center_shift - tilt shift (and the shape shrink inverted), with the tilt recomputed from that hour's
gate outlook and the profile in force at acceptance (ladder-history.jsonl). `hours.cap` is the per-side MW cap of each hour's round.
"""
import importlib.util
import json
import pickle
import sqlite3
import sys
import warnings

import numpy as np
import pandas as pd

from harness import CURVES, FEEDBACK, LEDGER, NATIVE_OFFSETS, STATE, WORK, clear, evaluate, remove_book
from shadow import profile_at

warnings.filterwarnings("ignore")
DATA2 = WORK / "dataset2.pkl"
L = np.linspace(0.0, 1.0, 10) ** 1.35
_spec = importlib.util.spec_from_file_location("cand_strategy", WORK / "worktree/src/strategy.py")
cand = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cand)


def build(first="2025-07-31"):
    """Assemble hours and residual curves for every released round from `first`, any cap or profile."""
    db = sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True)
    market = pd.read_sql("SELECT * FROM live_market ORDER BY delivery_utc", db)
    market["delivery_utc"] = pd.to_datetime(market.delivery_utc, utc=True)
    market = market.set_index("delivery_utc")
    outlook = pd.DataFrame([json.loads(j) for j in market.outlook_json], index=market.index).drop(
        columns=["delivery_utc"], errors="ignore")
    rows, residual, bad = [], [], 0
    net_by_day = {}  # mean net filled MW per hour of each delivery day, as the writer reads it for the lean
    query = ("SELECT r.round_id, r.evidence, s.data FROM rounds r JOIN results s USING(round_id) "
             "WHERE r.state='accepted' AND s.complete=1 AND s.data IS NOT NULL ORDER BY r.rowid")
    for round_id, evidence, data in db.execute(query):
        res = json.loads(data)
        if res.get("voided_by") or not res.get("orders"):
            continue
        orders = pd.DataFrame(res["orders"])
        orders["delivery_utc"] = pd.to_datetime(orders.delivery_utc, utc=True)
        day = orders.delivery_utc.iloc[0].date().isoformat()
        signed = orders.filled_mw.where(orders.side == "buy", -orders.filled_mw)
        net_by_day[day] = float(signed.groupby(orders.delivery_utc).sum().mean())
        path = CURVES / f"{day}.parquet"
        if day < first or not path.exists():
            continue
        accepted_at = pd.Timestamp(json.loads(evidence)["accepted_at"])
        curves = pd.read_parquet(path)
        curves["delivery_utc"] = pd.to_datetime(curves.delivery_utc, utc=True)
        cap = orders[orders.side == "buy"].groupby("delivery_utc").volume_mw.sum().max()
        profile = profile_at(accepted_at, cap)
        shift = np.zeros(24)
        hrs = pd.DatetimeIndex(sorted(orders.delivery_utc.unique()))
        shape_b, centers = 0.0, {}
        if profile:
            out_day = outlook.reindex(hrs)
            shift = cand.spread_tilt(out_day, profile.get("tilt")) + profile.get("center_shift", 0.0)
            previous = (orders.delivery_utc.iloc[0].date() - pd.Timedelta(days=1)).isoformat()
            if profile.get("net_lean_c") and previous in net_by_day:
                shift = shift + profile["net_lean_c"] * float(np.clip(net_by_day[previous] / cap, -1.0, 1.0))
            shape_b = float(profile.get("shape_b", 0.0))
            if shape_b:
                # center = fair + shift - b * (fair - mean fair): invert it with the day's mean of (center - shift).
                best = orders[orders.side == "buy"].groupby("delivery_utc").price_eur_mwh.max().reindex(hrs).to_numpy()
                plain = best + min(profile["buy_offsets"]) - shift
                centers = dict(zip(hrs, (plain - shape_b * np.nanmean(plain)) / (1.0 - shape_b)))
        for j, (delivery, g) in enumerate(orders.groupby("delivery_utc", sort=True)):
            b, s = g[g.side == "buy"], g[g.side == "sell"]
            c = curves[curves.delivery_utc == delivery].sort_values("price")
            if len(b) != 10 or s.empty or c.empty:
                continue
            curve = (c.price.to_numpy().round(4), c.supply.to_numpy(float), c.demand.to_numpy(float))
            bid, ask = b.price_eur_mwh.to_numpy().round(4), s.price_eur_mwh.to_numpy().round(4)
            buy, sell = b.volume_mw.to_numpy(float), s.volume_mw.to_numpy(float)
            da = float(g.day_ahead_price_eur_mwh.iloc[0])
            try:
                ub, ib = np.unique(bid, return_inverse=True)
                ua, ia = np.unique(ask, return_inverse=True)
                res_curve = remove_book(curve, ub, np.bincount(ib, buy), ua, np.bincount(ia, sell))
                price, fb, fs = clear(res_curve, bid, buy, ask, sell)
                ok = abs(price - da) < 2e-4 and abs(fb - b.filled_mw.sum()) < 0.01 and abs(fs - s.filled_mw.sum()) < 0.01
            except ValueError:
                ok = False
            if profile and shape_b:
                fair = centers[delivery]
            elif profile:
                fair = bid.max() + min(profile["buy_offsets"]) - shift[j]
            else:
                fair = (bid.max() + ask.min()) / 2
                ok = ok and abs((ask.min() - bid.max()) / 2 - 4.5) < 1e-3
            if not ok:
                bad += 1
                continue
            rows.append(dict(delivery_utc=delivery, round_id=round_id, fair=fair, cap=buy.sum(), da=da,
                             settle=float(g.realised_price_eur_mwh.iloc[0]), fill_buy=float(b.filled_mw.sum()),
                             fill_sell=float(s.filled_mw.sum()), pnl=float(g.pnl_eur.sum()), profiled=bool(profile)))
            residual.append(res_curve)
    hours = pd.DataFrame(rows).set_index("delivery_utc")
    hours["net"] = hours.fill_buy - hours.fill_sell
    hours["spread"] = hours.settle - hours.da
    hours = hours.join(outlook, how="left")
    with DATA2.open("wb") as out:
        pickle.dump((hours, residual), out, protocol=5)
    print(f"hours={len(hours)} days={hours.index.normalize().nunique()} skipped={bad} "
          f"caps={hours.groupby('cap').size().to_dict()} profiled_hours={int(hours.profiled.sum())}")


def load2():
    """Return (hours, residual curves) of the extended dataset."""
    with DATA2.open("rb") as src:
        return pickle.load(src)


def deployed_s_hat(hours, coef_csv=None):
    """Return the linear spread forecast per hour from a coefficient file (default: repo s_hat_coef.csv)."""
    from pathlib import Path
    coef = pd.read_csv(coef_csv or Path(__file__).parent / "s_hat_coef.csv", index_col=0)
    tilt = {"k": 1.0, "clip": 1e9, "intercept": float(coef.intercept.iloc[0]),
            "features": {n: (float(r.mu), float(r.sd), float(r.beta)) for n, r in coef.iterrows()}}
    return cand.spread_tilt(hours, tilt)


def rule_book(hours, s_hat, k=0.5, clip=10.0, buy=(4.5, 14.0), sell=(4.5, 14.0), midday=(10, 15), mid_min=18.0,
              scale=1.0, extra_shift=0.0):
    """Return (bid, buy MW, ask, sell MW) for the profile rule at each hour's own cap times `scale`."""
    n = len(hours)
    mw = (hours.cap.to_numpy() / 10.0 * scale)[:, None]
    center = hours.fair.to_numpy() + k * np.clip(s_hat, -clip, clip) + extra_shift
    bid = center[:, None] - (buy[0] + buy[1] * L)[None, :]
    ask = center[:, None] + (sell[0] + sell[1] * L)[None, :]
    bv = np.broadcast_to(mw, (n, 10)).copy()
    sv = bv.copy()
    if midday:
        hr = hours.index.hour.to_numpy()
        m = (hr >= midday[0]) & (hr <= midday[1])
        outer = NATIVE_OFFSETS[NATIVE_OFFSETS >= mid_min]
        ask[m] = 1e6
        sv[m] = 0.0
        ask[np.ix_(m, range(len(outer)))] = center[m, None] + outer[None, :]
        sv[np.ix_(m, range(len(outer)))] = 10.0 * mw[m] / len(outer)
    return bid, bv, ask, sv


def native_book2(hours, scale=1.0):
    """Return the native V3 ladder at each hour's own cap times `scale`."""
    center = hours.fair.to_numpy()[:, None]
    mw = np.broadcast_to((hours.cap.to_numpy() / 10.0 * scale)[:, None], (len(hours), 10)).copy()
    return center - NATIVE_OFFSETS[None, :], mw, center + NATIVE_OFFSETS[None, :], mw.copy()


def grade(first):
    """Print native vs rule variants on days from `first`, using each hour's real cap and rival book."""
    hours, residual = load2()
    keep = np.flatnonzero(hours.index >= pd.Timestamp(first, tz="UTC"))
    hours = hours.iloc[keep]
    residual = [residual[i] for i in keep]
    day = hours.index.normalize()
    s_hat = deployed_s_hat(hours)
    base = evaluate(hours, residual, native_book2(hours))
    print(f"{day.nunique()} days from {first}; caps {hours.groupby('cap').size().div(24).round(1).to_dict()} days; "
          f"actual P&L {hours.pnl.sum()/1e3:+,.0f}k; native counterfactual {base.pnl.sum()/1e3:+,.0f}k; "
          f"mean spread {hours.spread.mean():+.1f}; mean x {(hours.da - hours.fair).mean():+.1f}")
    variants = {
        "tight14": dict(k=0, midday=None), "tight14+mid": dict(k=0), "LIVE k.5 c10": dict(),
        "k.25 c10": dict(k=0.25), "k1 c10": dict(k=1.0), "k1 c20": dict(k=1.0, clip=20),
        "b14 s20 +mid k.5": dict(sell=(4.5, 20.0)), "b2/14 s17 +mid k.5": dict(buy=(2.0, 14.0), sell=(4.5, 17.0)),
        "span10 +mid k.5": dict(buy=(4.5, 10.0), sell=(4.5, 10.0)), "span20 +mid k.5": dict(buy=(4.5, 20.0), sell=(4.5, 20.0)),
        "native +mid k.5": dict(buy=(4.5, 30.5), sell=(4.5, 30.5)), "LIVE mid 9-16": dict(midday=(9, 16)),
        "LIVE no mid": dict(midday=None), "LIVE shift+5": dict(extra_shift=5.0), "LIVE shift+10": dict(extra_shift=10.0),
        "LIVE shift-5": dict(extra_shift=-5.0),
    }
    for name, kw in variants.items():
        res = evaluate(hours, residual, rule_book(hours, s_hat, **kw))
        d = (res.pnl - base.pnl).groupby(day).sum()
        t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d))) if len(d) > 2 and d.std() > 0 else 0.0
        halves = "/".join(f"{h.sum()/1e3:+.0f}" for h in np.array_split(d, 2))
        print(f"{name:22} tot {res.pnl.sum()/1e3:>+8,.0f}k  d vs native {d.sum()/1e3:>+7,.0f}k t {t:+.2f} halves {halves} "
              f"net {res.net.mean():+6.1f} |net| {res.net.abs().mean():5.1f}", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build(*sys.argv[2:3])
    elif sys.argv[1] == "grade":
        grade(sys.argv[2] if len(sys.argv) > 2 else "2026-05-26")
