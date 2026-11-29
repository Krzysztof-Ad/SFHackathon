"""Compare our accepted live books with the native V3 ladder they replaced, on released curves.

Usage: python shadow.py FIRST_DAY [LAST_DAY]      (delivery days, ISO dates; fetches missing curves)
For each settled delivery day it strips our accepted rungs from the released curve, checks that
reinserting them reproduces official clearing and fills, re-clears the native equal-MW V3 ladder
at the same center and cap, and prints actual minus native P&L. The center comes from the ladder
profile in force when the book was accepted (PROFILE_LOG, appended whenever ladder.json changes);
books accepted with no profile are native and score a zero difference.
"""
import json
import sqlite3
import sys
from datetime import date, timedelta

import numpy as np
import pandas as pd

from harness import CURVES, FEEDBACK, LEDGER, NATIVE_OFFSETS, WORK, clear, remove_book

PROFILE_LOG = WORK / "ladder-history.jsonl"


def profile_at(accepted_at, cap):
    """Return the ladder profile entry active for this cap at an acceptance time, or None for native."""
    active = None
    if PROFILE_LOG.exists():
        for line in PROFILE_LOG.read_text().splitlines():
            row = json.loads(line)
            if pd.Timestamp(row["at"]) <= accepted_at:
                active = row["profile"]
    if not active:
        return None
    return active.get(str(int(round(cap))), active.get("default"))


def grade_day(db, day, fetch=None):
    """Return a dict with actual and native-shadow P&L for one delivery day, or None if unreleased."""
    row = db.execute(
        "SELECT r.evidence, s.data FROM rounds r JOIN results s USING(round_id) WHERE r.state='accepted' "
        "AND s.complete=1 AND substr(json_extract(r.payload,'$.orders[0].delivery_utc'),1,10)=? "
        "ORDER BY r.rowid DESC LIMIT 1", (day.isoformat(),)).fetchone()
    if not row:
        return None
    accepted_at = pd.Timestamp(json.loads(row[0])["accepted_at"])
    res = json.loads(row[1])
    if res.get("voided_by"):
        return None
    path = CURVES / f"{day.isoformat()}.parquet"
    if not path.exists():
        if fetch is None:
            return None
        payload = fetch(day)
        frames = [pd.DataFrame({"delivery_utc": p["delivery_start"], "price": p["price_eur_mwh"],
                                "supply": p["cumulative_supply_mw"], "demand": p["cumulative_demand_mw"]})
                  for p in payload.get("products", [])]
        if not frames:
            return None
        pd.concat(frames, ignore_index=True).to_parquet(path)
    curves = pd.read_parquet(path)
    curves["delivery_utc"] = pd.to_datetime(curves.delivery_utc, utc=True)
    orders = pd.DataFrame(res["orders"])
    orders["delivery_utc"] = pd.to_datetime(orders.delivery_utc, utc=True)
    out = dict(day=day.isoformat(), actual=0.0, native=0.0, hours=0, bad=0, net=0.0, native_net=0.0, cap=0.0,
               spread=0.0, profiled=False)
    for delivery, g in orders.groupby("delivery_utc", sort=True):
        b, s = g[g.side == "buy"], g[g.side == "sell"]
        c = curves[curves.delivery_utc == delivery].sort_values("price")
        if c.empty or b.empty or s.empty:
            out["bad"] += 1
            continue
        curve = (c.price.to_numpy().round(4), c.supply.to_numpy(float), c.demand.to_numpy(float))
        bid, ask = b.price_eur_mwh.to_numpy().round(4), s.price_eur_mwh.to_numpy().round(4)
        buy, sell = b.volume_mw.to_numpy(float), s.volume_mw.to_numpy(float)
        da, settle = float(g.day_ahead_price_eur_mwh.iloc[0]), float(g.realised_price_eur_mwh.iloc[0])
        try:
            ub, ib = np.unique(bid, return_inverse=True)
            ua, ia = np.unique(ask, return_inverse=True)
            residual = remove_book(curve, ub, np.bincount(ib, buy), ua, np.bincount(ia, sell))
            price, fb, fs = clear(residual, bid, buy, ask, sell)
        except ValueError:
            out["bad"] += 1
            continue
        if abs(price - da) > 2e-4 or abs(fb - b.filled_mw.sum()) > 0.01 or abs(fs - s.filled_mw.sum()) > 0.01:
            out["bad"] += 1
            continue
        cap = buy.sum()
        profile = profile_at(accepted_at, cap)
        if profile:
            center = bid.max() + min(profile["buy_offsets"]) - profile.get("center_shift", 0.0)
            out["profiled"] = True
        else:
            center = (bid.max() + ask.min()) / 2
        rung = np.full(10, cap / 10)
        n_price, n_buy, n_sell = clear(residual, center - NATIVE_OFFSETS, rung, center + NATIVE_OFFSETS, rung)
        net, n_net = fb - fs, n_buy - n_sell
        out["actual"] += net * (settle - da)
        out["native"] += n_net * (settle - FEEDBACK * (n_net - net) - n_price)
        out["net"] += net
        out["native_net"] += n_net
        out["spread"] += settle - da
        out["hours"] += 1
        out["cap"] = cap
    for key in ("net", "native_net", "spread"):
        out[key] = out[key] / max(out["hours"], 1)
    return out


def main():
    first = date.fromisoformat(sys.argv[1])
    last = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else first + timedelta(days=4000)
    from sfhackathon import connect
    db = sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True)
    newest = db.execute("SELECT max(substr(json_extract(r.payload,'$.orders[0].delivery_utc'),1,10)) FROM rounds r "
                        "JOIN results s USING(round_id) WHERE s.complete=1").fetchone()[0]
    last = min(last, date.fromisoformat(newest))
    total = 0.0
    with connect(timeout=10.0, max_retries=2) as client:
        fetch = lambda d: client.get_day_ahead_curves(delivery_from=d, delivery_to=d + timedelta(days=1))
        d = first
        while d <= last:
            r = grade_day(db, d, fetch)
            if r and r["hours"]:
                diff = r["actual"] - r["native"]
                total += diff
                print(f"{r['day']} cap {r['cap']:5.0f} {'profile' if r['profiled'] else 'native '} spread {r['spread']:+7.1f} "
                      f"net {r['net']:+7.1f} (native {r['native_net']:+7.1f}) actual {r['actual']:>10,.0f} "
                      f"native {r['native']:>10,.0f} diff {diff:>+9,.0f} cum {total:>+10,.0f} bad {r['bad']}")
            d += timedelta(days=1)


if __name__ == "__main__":
    main()
