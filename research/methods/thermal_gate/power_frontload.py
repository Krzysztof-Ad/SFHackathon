"""Compare steeper powers and the original ten-step front taper at a fixed V3 buffer."""

import argparse
import hashlib
import inspect
from pathlib import Path

import numpy as np
import pandas as pd

from buffer_span import LAMBDA, PINNED_STRATEGY_SHA256, SPANS, auction_inputs, clear_many, legal, strategy

BASE=("equal135",30.5)
EQUAL=np.full(10,6.)
FRONT=np.array([9.,8.4,7.8,6.9,6.,5.4,4.8,4.2,3.9,3.6])
BOOKS={}
for span in SPANS:
    for mode,power,volume in (("equal135",1.35,EQUAL),("equal150",1.5,EQUAL),
                              ("equal180",1.8,EQUAL),("front135",1.35,FRONT)):
        BOOKS[mode,span]=(strategy._ladder_offsets(10,4.5,span) if power==1.35
                          else 4.5+span*np.linspace(0,1,10)**power,volume)


def day_rows(day):
    """Reclear the nine candidates and three same-span controls on proven residual markets."""
    out=[]
    for hour,n_bid,n_ask,caps,residual,settle,price,actual,_ in auction_inputs(day):
        center=(n_bid[0]+n_ask[0])/2
        for (mode,span),(offset,mw) in BOOKS.items():
            if span==30.5 and mode in ("equal135","front135"):
                b,bv,s,sv=n_bid,mw,n_ask,mw
            else:
                b,bv,s,sv=legal(center,offset,mw,caps)
            clearing,buy,sell=clear_many(*residual,b,bv,s,sv)
            n=buy-sell
            cash=n*(settle-clearing)
            out.append((day,hour,mode,span,cash,n,buy+sell,n*(n-actual)))
    return out


def report(x):
    """Compare each shape with the native and equal-size same-span controls."""
    windows=(("older","2025-07-31","2025-12-13"),
             ("dec_late","2025-12-14","2025-12-31"),
             ("january","2026-01-01","2026-01-31"),
             ("february","2026-02-01","2026-02-09"),
             ("recent","2025-12-14","2026-02-09"))
    marks=["cash","fb_half","fb","fb2","s5","s15"]
    rows=[]
    for label,a,b in windows:
        d=x[x.day.between(a,b)]
        base=d[(d.mode_name==BASE[0])&(d.span==BASE[1])].set_index("time")
        for (mode,span),y in d.groupby(["mode_name","span"]):
            y=y.set_index("time")
            span_control=d[(d.mode_name=="equal135")&(d.span==span)].set_index("time")
            gross_daily=y.cash.groupby(y.day).sum()
            paired=(y.fb-span_control.fb).groupby(y.day).sum()
            dq=(y.net-span_control.net).abs().sum()
            rows.append({"window":label,"days":len(gross_daily),"mode":mode,"span":span,
                         **{k+"_vs_native":(y[k]-base[k]).sum() for k in marks},
                         **{k+"_vs_span":(y[k]-span_control[k]).sum() for k in marks},
                         "vs_span_drop2":paired.sum()-paired.nlargest(2).sum(),
                         "vs_span_5_changed":paired.sum()-5*dq,"vs_span_changed_mwh":dq,
                         "gross_mwh":y.mwh.sum(),"worst":gross_daily.min()})
    return pd.DataFrame(rows)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--start",default="2025-12-14")
    p.add_argument("--end",default="2026-02-09")
    a=p.parse_args()
    if hashlib.sha256(Path(inspect.getfile(strategy)).read_bytes()).hexdigest()!=PINNED_STRATEGY_SHA256:
        p.error("Replay in the pinned V3 environment")
    a.output.mkdir(parents=True,exist_ok=True)
    data=[]
    for day in pd.date_range(a.start,a.end).strftime("%Y-%m-%d"):
        try:
            data.extend(day_rows(day))
        except (OSError,ValueError,KeyError) as e:
            print("Unavailable",day,e,flush=True)
    x=pd.DataFrame(data,columns=["day","time","mode_name","span","cash","net","mwh","delta_feedback"])
    for name,val in (("fb_half",.5),("fb",1.),("fb2",2.)):
        x[name]=x.cash-val*LAMBDA*x.delta_feedback
    for charge in (5,15):
        x[f"s{charge}"]=x.fb-charge*x.mwh
    stats=report(x)
    x.to_parquet(a.output/"hourly.parquet",index=False)
    stats.to_csv(a.output/"summary.csv",index=False)
    show=["window","days","mode","span","fb_vs_native","fb_vs_span","fb2_vs_span",
          "s5_vs_span","s15_vs_span","vs_span_drop2","worst"]
    print(stats[show].round(2).to_string(index=False),flush=True)
