"""Freeze and reclear the registered uncrossed 25% volume-quantile V5 blend."""

import argparse
import hashlib
import json
from pathlib import Path
import time

import numpy as np
import pandas as pd

from candidate import db
from frozen import DATA
from mixed_two import V5, mixture
from v5_score import clear_many, strip

POLICIES = ("native", "quantile25", "pure", "mixed", "cap5")


def load(path):
    """Read one complete source or paper receipt."""
    return json.loads(path.read_text())


def dates(output):
    """Keep the original registration and the separate all-books-frozen extension."""
    return (load(output / "registration.json")["delivery_days"],
            load(output / "book-window.json")["book_days"])


def source(day):
    """Read the exact originally signed V5 grid and the pinned native shadow, including audited mixed gates."""
    receipt = load(V5 / f"{day}.json")
    obj = mixture(day, receipt)
    if obj is None:
        raise FileNotFoundError("No native shadow")
    grid, native_proof = obj
    f = V5 / f"forecast-{day}.parquet"
    if hashlib.sha256(f.read_bytes()).hexdigest() != receipt["forecast_sha256"]:
        raise ValueError("Changed original forecast")
    forecast = pd.read_parquet(f, columns=["da", "physical_spread"])
    if not forecast.index.equals(grid.index.get_level_values(0).unique()):
        raise ValueError("Forecast and book UTC grids differ")
    return receipt, grid, native_proof, forecast


def plans(r, grid, forecast):
    """Build each same-round control and the independent legal ten-rung convex combination."""
    cap = r["order_constraints"]
    floor, ceiling = cap["price_floor_eur_mwh"], cap["price_cap_eur_mwh"]
    hours = {}
    for t, g in grid.groupby(level=0):
        mw = g.mw.to_numpy()
        tape = g.pure_mw.to_numpy()
        if not np.all(mw == 6) or (tape <= 0).any() or not np.isclose(tape.sum(), 60):
            raise ValueError("Unexpected source volumes")
        idx = np.searchsorted(tape.cumsum(), np.arange(3, 60, 6), side="left")
        bid, ask = g.buy.to_numpy(), g.sell.to_numpy()
        vbid, vask = g.pure_buy.to_numpy(), g.pure_sell.to_numpy()
        if bid.max() >= ask.min() or vbid.max() >= vask.min():
            raise ValueError("Crossed source book")
        blend_bid = np.round(.75 * bid + .25 * vbid[idx], 4)
        blend_ask = np.round(.75 * ask + .25 * vask[idx], 4)
        if blend_bid.max() >= blend_ask.min() or blend_bid.min() < floor or blend_ask.max() > ceiling:
            raise ValueError("Rounded candidate crosses or violates the brief")
        row = forecast.loc[t]
        target = row.da + np.clip(row.physical_spread / .45, -35, 35)
        move = np.round(np.clip(target - (bid[0]+ask[0])/2, -5, 5), 4)
        if bid.min()+move < floor or ask.max()+move > ceiling:
            move = 0
        hours[t] = {
            "native": (bid, ask, mw),
            "quantile25": (blend_bid, blend_ask, mw),
            "pure": (vbid, vask, tape),
            "mixed": (g.mixed_buy.to_numpy(), g.mixed_sell.to_numpy(), mw),
            "cap5": ((bid+move).round(4), (ask+move).round(4), mw),
        }
    return hours


def watch(output, seconds):
    """Preserve every complete legal candidate during the registered open gate."""
    initial, complete = dates(output)
    stop = time.monotonic() + seconds
    while time.monotonic() < stop:
        for day in sorted(set(initial+complete)):
            dest = output / f"book-{day}.json"
            rfile = V5 / f"{day}.json"
            if dest.exists() or not rfile.exists():
                continue
            receipt = load(rfile)
            deadline = pd.Timestamp(receipt["deadline"])
            if pd.Timestamp.now(tz="UTC") >= deadline - pd.Timedelta(seconds=1):
                continue
            try:
                r, q, proof, forecast = source(day)
                computed = plans(r, q, forecast)
                now = pd.Timestamp.now(tz="UTC")
                if now >= deadline - pd.Timedelta(seconds=1):
                    continue
                rows = [[str(t), *(v.tolist() for v in b["quantile25"])] for t, b in computed.items()]
                content = json.dumps({"day":day,"round_id":r["round_id"],"deadline":str(deadline),
                                      "captured":str(now),"native_sha":proof,"v5_sha":r["no_trail_sha256"],
                                      "rows":rows},sort_keys=True)
                tmp = dest.with_suffix(".tmp")
                tmp.write_text(content)
                tmp.rename(dest)
                print("Frozen",day,now,hashlib.sha256(content.encode()).hexdigest(),flush=True)
            except (OSError, ValueError, KeyError, IndexError) as error:
                print(day,type(error).__name__,str(error),flush=True)
        if (output / f"book-{complete[-1]}.json").exists():
            return
        time.sleep(.6)


def audit_rows(r, paper, computed, proof):
    """Require the replay price matrix to exactly recover the earlier frozen book."""
    native_sha = paper.get("native_sha", proof)
    if native_sha != proof:
        # The first capture can have the same accepted book from the ledger while
        # the auxiliary native JSON is still being written.
        with db() as con:
            row = con.execute("select payload,evidence from rounds where round_id=? and state='accepted'",
                              (r["round_id"],)).fetchone()
        if row is None or hashlib.sha256("".join(row).encode()).hexdigest() != native_sha:
            raise ValueError("Frozen native proof differs from both verified sources")
    if (paper["round_id"] != r["round_id"] or paper["v5_sha"] != r["no_trail_sha256"]
            or pd.Timestamp(paper["captured"]) >= pd.Timestamp(r["deadline"])
            or len(paper["rows"]) != 24):
        raise ValueError("Frozen book identity or deadline differs")
    for hour, buy, sell, mw in paper["rows"]:
        if not np.array_equal(computed[pd.Timestamp(hour)]["quantile25"], [buy,sell,mw]):
            raise ValueError("Frozen submitted-price grid differs")


def reclear(day, output, fresh):
    """Remove all actual accepted orders, verify official market marks, and score each counterfactual."""
    r, grid, proof, forecast = source(day)
    prices = plans(r, grid, forecast)
    if fresh:
        audit_rows(r, load(output / f"book-{day}.json"), prices, proof)
    curve = DATA / f"curves-{day}-{(pd.Timestamp(day)+pd.Timedelta(days=1)).date()}.parquet"
    if not curve.exists():
        raise FileNotFoundError("No released curve")
    with db() as con:
        row = con.execute("select data from results where complete=1 and round_id=?",(r["round_id"],)).fetchone()
    if not row:
        raise FileNotFoundError("No settled result")
    result = json.loads(row[0])
    actual = pd.DataFrame(result["orders"])
    if result.get("voided_by") or len(actual) != 480:
        raise ValueError("Missing actual 480-row complete book")
    actual.index = pd.to_datetime(actual.delivery_utc,utc=True)
    curves = pd.read_parquet(curve).groupby("delivery_utc")
    scored = []
    for t, variants in prices.items():
        order = actual.loc[[t]]
        market = strip(curves.get_group(t),order)
        settlement = order.realised_price_eur_mwh.iloc[0]
        actual_cash = order.pnl_eur.sum()
        actual_position = order.energy_mwh.sum()
        if abs(actual_cash - actual_position*(settlement-order.day_ahead_price_eur_mwh.iloc[0])) > .01:
            raise ValueError("Official cash does not reconcile")
        rec = dict(time=t,day=day,actual=actual_cash,fresh=fresh)
        for name,(bid,ask,mw) in variants.items():
            clearing,buy,sell = clear_many(*market,bid,mw,ask,mw)
            rec[name] = (buy-sell)*(settlement-clearing)
            rec[name+"_net"] = buy-sell
        scored.append(rec)
    return scored


def table(frame):
    """Report gross and adverse price impact on changes in signed position."""
    for policy in POLICIES:
        edge = frame[policy]-frame.native
        dx = (frame[policy+"_net"]-frame.native_net).abs()
        by = frame.groupby("day")[policy].sum()
        e = edge.groupby(frame.day).sum()
        print(policy,"days",len(by),"gross",round(by.sum(),2),"edge",round(e.sum(),2),
              "drop2",round(e.sum()-e.nlargest(2).sum(),2),
              "fee5",round(e.sum()-5*dx.sum(),2),"fee15",round(e.sum()-15*dx.sum(),2),
              "worst",round(by.min(),2),"wins",e.gt(.01).sum(),"changed_mwh",round(dx.sum(),2),flush=True)


def peers(frame, output):
    """Pair exact noon-to-noon paper cash with observed same-period actual named returns."""
    from evening_grade import marks, TEAMS

    board = marks()
    rows=[]
    for end in board.index:
        start = end-pd.Timedelta(days=1)
        if start not in board.index:
            continue
        h = frame.reindex(pd.date_range(start,end,freq="h",inclusive="left"))
        if h.native.isna().any():
            continue
        a = h[[*POLICIES,"actual"]].sum()
        change = board.loc[end]-board.loc[start]
        if abs(a.actual-change[TEAMS[0]])>3:
            raise ValueError(f"Official cash and board mismatch at {end}")
        rows.append({"end":end,**a.to_dict(),**change[TEAMS[1:]].to_dict()})
    matched = pd.DataFrame(rows)
    if matched.empty:
        return
    matched.to_csv(output / "peer-windows.csv",index=False)
    for name,lo,hi in (("Oct1-Dec13", "2025-10-01","2025-12-13"),("Dec14+", "2025-12-14","2025-12-30")):
        g = matched[matched.end.dt.strftime("%Y-%m-%d").between(lo,hi)]
        totals = g.select_dtypes("number").sum()
        print(name,"noon windows",len(g),totals.round(2).to_dict(),
              "quantile margins", (totals.quantile25-totals[TEAMS[1:]]).round(2).to_dict(),flush=True)


def grade(output,end):
    """Keep historical and predeadline-derived forward evidence distinct."""
    initial,complete = dates(output)
    records=[]
    for d in pd.date_range("2025-07-31",end):
        day = str(d.date())
        is_forward = day in initial or day in complete
        fresh = is_forward and day in complete
        try:
            records.extend(reclear(day,output,fresh))
        except (OSError,ValueError,KeyError,IndexError) as error:
            print("Unavailable",day,type(error).__name__,str(error),flush=True)
    x = pd.DataFrame(records).set_index("time").sort_index()
    x.to_parquet(output / "hourly.parquet")
    for name,lo,hi in (("early","2025-07-31","2025-09-30"),("middle","2025-10-01","2025-12-13"),
                       ("recent","2025-12-14","2025-12-30"),("original",initial[0],initial[-1]),
                       ("all_frozen",complete[0],complete[-1])):
        sub = x[x.day.between(lo,hi)]
        if not sub.empty:
            print(name,flush=True)
            table(sub)
    peers(x,output)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--end",default="2025-12-30")
    p.add_argument("--watch",type=int,default=0)
    a=p.parse_args()
    if a.watch:
        watch(a.output,a.watch)
    else:
        grade(a.output,a.end)
