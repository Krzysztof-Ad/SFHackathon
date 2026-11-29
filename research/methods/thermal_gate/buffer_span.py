"""Exact 60 MW pinned V3 buffer/span factorial with released curves and scoreboards."""

import argparse
import hashlib
import inspect
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sfhackathon import strategy
from sfhackathon.strategy import _ladder_offsets, _split_cap_mw

from candidate import db
from native_shadow import native_arrays, trial_shadow
from frozen import DATA
from outer_rung import NATIVE, V5
from v5_score import clear_many, strip

BUFFERS, SPANS = (4.5, 2.5, 2., 1.5, 1.), (30.5, 22., 14.)
GRID = {(b,s): _ladder_offsets(10,buffer=b,span=s) for b in BUFFERS for s in SPANS}
PINNED_STRATEGY_SHA256="8e92a83680d3bc51cdc4798ba8a8adf5a231ba035423aebe1f6ad734c0a45c99"
LAMBDA=.01843
TEAM="2Good2BeTrue"


def legal(center, offsets, size, caps):
    """Reproduce pinned per-side exclusion, bound clamping and tick rounding at native kW."""
    floor,ceiling=caps["price_floor_eur_mwh"],caps["price_cap_eur_mwh"]
    bid=np.array([round(float(p),4) for p in center-offsets])
    ask=np.array([round(float(p),4) for p in center+offsets])
    buy,sell=bid>=floor,ask<=ceiling
    return np.minimum(bid[buy],ceiling),size[buy],np.maximum(ask[sell],floor),size[sell]


def native_gate(day):
    """Recover native prices from the predeadline V3 proof, without requiring a physical forecast."""
    saved = NATIVE/f"ladders-{day}.json"
    if saved.exists():
        raw = json.loads(saved.read_text())
        receipt = {"round_id":raw["round_id"],"game_id":raw["game_id"],
                   "deadline":raw["logged_deadline"],"order_constraints":raw["order_constraints"]}
        if max(pd.Timestamp(raw[k]) for k in ("capture_time","server_verified_at")) >= pd.Timestamp(receipt["deadline"]):
            raise ValueError("Native source was frozen after deadline")
    else:
        raw = None
        receipt = json.loads((V5/f"{day}.json").read_text())
        if pd.Timestamp(receipt["server_after_book"]) >= pd.Timestamp(receipt["deadline"]):
            raise ValueError("Gate identity was sealed after deadline")
    with db() as c:
        row = c.execute("select payload,evidence from rounds where round_id=? and state='accepted'",
                        (receipt["round_id"],)).fetchone()
    if row is None:
        raise FileNotFoundError("No accepted native book or trial reference on this gate")
    payload, proof = map(json.loads,row)
    if (
        proof["game_id"] != receipt["game_id"] or proof["round_id"] != receipt["round_id"]
        or proof["submission_id"] != payload["submission_id"] or proof["order_count"] != 480
        or pd.Timestamp(proof["accepted_at"]) >= pd.Timestamp(receipt["deadline"])
        or (raw and hashlib.sha256(row[0].encode()).hexdigest()
            != raw["incumbent_acceptance"]["book_sha256"])
    ):
        raise ValueError("Accepted native identity differs")
    original = trial_shadow(receipt["round_id"],proof["accepted_at"],receipt["deadline"])
    original = original or (raw["full_v3"] if raw else payload["orders"])
    hours=pd.date_range(day,periods=24,freq="h",tz="UTC")
    bid,ask,mw=native_arrays(original,hours)
    center=(bid[:,0]+ask[:,0])/2
    span=GRID[4.5,30.5]
    if not (np.all(mw==6) and np.max(abs(bid-(center[:,None]-span)))<=.00011
            and np.max(abs(ask-(center[:,None]+span)))<=.00011):
        raise ValueError("Original book is not the pinned 60 MW ladder")
    return receipt,hours,bid,ask


def auction_inputs(day):
    """Yield original prices, proven official marks and residual curve per product."""
    r,hours,native_bids,native_asks=native_gate(day)
    caps=r["order_constraints"]
    if (caps["max_buy_mw_per_product"],caps["max_sell_mw_per_product"],
        caps["max_orders_per_side_per_product"])!=(60,60,10):
        raise ValueError("Wrong phase")
    path=DATA/f"curves-{day}-{(pd.Timestamp(day)+pd.Timedelta(days=1)).date()}.parquet"
    if not path.exists():raise FileNotFoundError("Missing released curve")
    with db() as c:
        row=c.execute("select data from results where round_id=? and complete=1",(r["round_id"],)).fetchone()
    if not row:raise FileNotFoundError("Missing final settlement")
    official=json.loads(row[0])
    orders=pd.DataFrame(official["orders"])
    if official.get("voided_by") or len(orders)!=480 or official["game_id"]!=r["game_id"]:
        raise ValueError("Invalid actual final result")
    orders.index=pd.to_datetime(orders.delivery_utc,utc=True)
    tape=pd.read_parquet(path).groupby("delivery_utc")
    for h,n_bid,n_ask in zip(hours,native_bids,native_asks,strict=True):
        own=orders.loc[[h]]
        residual=strip(tape.get_group(h),own)
        settle,price=own[["realised_price_eur_mwh","day_ahead_price_eur_mwh"]].iloc[0]
        real_pos,actual_cash=own.energy_mwh.sum(),own.pnl_eur.sum()
        if abs(actual_cash-real_pos*(settle-price))>.01:
            raise ValueError("Official signed settlement mismatch")
        yield h,n_bid,n_ask,caps,residual,settle,price,real_pos,actual_cash


def day_rows(day):
    """Evaluate the fixed buffer/span grid on the proven market sources."""
    v=np.array(_split_cap_mw(60,10))
    out=[]
    for h,n_bid,n_ask,caps,residual,settle,price,real_pos,actual_cash in auction_inputs(day):
        center=(n_bid[0]+n_ask[0])/2
        native_net=None
        for (buffer,span),off in GRID.items():
            if native_net is None:
                bid,buy_mw,ask,sell_mw=n_bid,v,n_ask,v
            else:
                bid,buy_mw,ask,sell_mw=legal(center,off,v,caps)
            clearing,buy,sell=clear_many(*residual,bid,buy_mw,ask,sell_mw)
            net,gross=buy-sell,buy+sell
            if native_net is None:native_net=net
            fixed_net=buy_mw[bid>price].sum()-sell_mw[ask<price].sum()
            cash=net*(settle-clearing)
            feedback=cash-LAMBDA*net*(net-real_pos)
            out.append((day,h,buffer,span,cash,feedback,gross,abs(net-native_net),
                        fixed_net*(settle-price),actual_cash,clearing-price))
    return out


def report(frame,end):
    """Summarize every frozen factorial case on all predetermined era and monthly splits."""
    era=[("all","2025-07-31",end),("early","2025-07-31","2025-09-30"),
         ("middle","2025-10-01","2025-12-13"),("dec_late","2025-12-14","2025-12-31"),
         ("january","2026-01-01",end)]
    for p in pd.period_range("2025-07",end,freq="M"):
        era.append((str(p),str(p.start_time.date()),str(p.end_time.date())))
    rows=[]
    names=["cash","feedback","s5","s15","increment5","increment15","fixed_book"]
    for window,left,right in era:
        x=frame[frame.day.between(left,right)]
        if x.empty:continue
        base=x[(x.buffer==4.5)&(x.span==30.5)].groupby("day")[names].sum()
        for (b,s),g in x.groupby(["buffer","span"]):
            day=g.groupby("day")[names].sum()
            diff=day-base
            raw=day.cash.to_numpy()
            equity=np.r_[0.,np.cumsum(raw)]
            rows.append({"window":window,"days":len(day),"buffer":b,"span":s,
                         **{k:day[k].sum() for k in names},**{k+"_edge":diff[k].sum() for k in names},
                         "worst":raw.min(),"drawdown":(np.maximum.accumulate(equity)-equity).max(),
                         "drop2":diff.feedback.sum()-diff.feedback.nlargest(2).sum(),
                         "gross_mwh":g.mwh.sum(),"changed_mwh":g.changed_mwh.sum()})
    return pd.DataFrame(rows)


def ranks(frame,board,last):
    """Replace our own matched returns and preserve observed cash on ungradable windows."""
    levels={}
    for p in board.glob("????-??-??.json"):
        b=json.loads(p.read_text())
        if len(b["entries"])==21:
            levels[pd.Timestamp(b["as_of_simulated_at"])]={
                e["team_name"]:e["released_pnl_eur"] for e in b["entries"]}
    rows=[]
    native=frame[(frame.buffer==4.5)&(frame.span==30.5)].set_index("time")
    for name,a,b in (("middle","2025-10-01","2025-12-13"),
                     ("dec_late","2025-12-14","2025-12-31"),("january","2026-01-01",last)):
        cutoffs=[t for t in sorted(levels) if a<=str(t.date())<=b]
        if not cutoffs:continue
        start=cutoffs[0]-pd.Timedelta(days=1)
        end=cutoffs[-1]
        changed_hours=[]
        matched=0
        actual=0.
        for cutoff in cutoffs:
            prev=cutoff-pd.Timedelta(days=1)
            h=pd.date_range(prev,cutoff,inclusive="left",freq="h")
            sample=native.reindex(h)
            if prev not in levels or sample.actual.isna().any():
                continue
            official=levels[cutoff][TEAM]-levels[prev][TEAM]
            if abs(sample.actual.sum()-official)>3:
                raise ValueError("Our daily score change disagrees with official noon release")
            changed_hours.extend(h)
            actual+=official
            matched+=1
        right=levels[end]
        truth=[right[k] for k in right if k!=TEAM]
        if not changed_hours:continue
        for (b,s),g in frame.groupby(["buffer","span"]):
            book=g.set_index("time").reindex(changed_hours)
            if book.cash.isna().any():continue
            for scenario in ("cash","feedback","s5","s15"):
                paper=book[scenario].sum()
                score=right[TEAM]-actual+paper
                rank=1+sum(x>score for x in truth)
                rows.append(dict(window=name,start=str(start),cutoff=str(end),windows=len(cutoffs),
                                 matched=matched,buffer=b,span=s,scenario=scenario,trading_cash=paper,
                                 ending_score=score,rank=rank,gap_top5=score-sorted(truth,reverse=True)[4],
                                 actual_score=right[TEAM]))
    return pd.DataFrame(rows)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--board",type=Path,required=True)
    p.add_argument("--end",required=True)
    a=p.parse_args()
    path=Path(inspect.getfile(strategy))
    if hashlib.sha256(path.read_bytes()).hexdigest()!=PINNED_STRATEGY_SHA256:
        p.error("Run using the pinned f0b3bba strategy environment")
    a.output.mkdir(parents=True,exist_ok=True)
    rows=[]
    for d in pd.date_range("2025-07-31",a.end).strftime("%Y-%m-%d"):
        try:rows.extend(day_rows(d))
        except (OSError,ValueError,KeyError) as error:print("Unavailable",d,error,flush=True)
    f=pd.DataFrame(rows,columns=["day","time","buffer","span","cash","feedback","mwh",
                                 "changed_mwh","fixed_book","actual","price_change"])
    for n in (5,15):
        f[f"s{n}"]=f.feedback-n*f.mwh
        f[f"increment{n}"]=f.feedback-n*f.changed_mwh
    result=report(f,a.end)
    field=ranks(f,a.board,a.end)
    f.to_parquet(a.output/"hourly.parquet",index=False)
    result.to_csv(a.output/"summary.csv",index=False)
    field.to_csv(a.output/"field.csv",index=False)
    cols=["buffer","span","cash_edge","feedback_edge","s5_edge","s15_edge","increment5_edge",
          "worst","drawdown","drop2","changed_mwh"]
    for w in ("all","early","middle","dec_late","january"):
        print(w, result[result.window.eq(w)].sort_values("feedback_edge",ascending=False)[cols].round(2).to_string(index=False),flush=True)
    if not field.empty:
        print(field[field.scenario.eq("feedback")].sort_values(["window","rank","ending_score"]).groupby("window").head(3).round(2).to_string(index=False))
