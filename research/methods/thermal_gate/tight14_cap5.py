"""Reclear the fixed daylight Tight14 and original capped V5 center cross at 60 MW."""

import argparse
from functools import lru_cache
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from candidate import db
from evening_grade import TEAMS, marks
from frozen import DATA
from quantile_blend import plans, source
from v5_score import strip, clear_many

RULES = ("native", "cap5", "daylight14", "combined")
DEF = 4.5 + 14 * np.linspace(0, 1, 10) ** 1.35


def books(native, capped, hour):
    """Preserve the original all-hour capped move and tighten offsets only during 06–17 UTC."""
    bid, ask, mw = native
    if not 6 <= hour <= 17:
        return {"native":native,"cap5":capped,"daylight14":native,"combined":capped}
    v3_center = (bid[0]+ask[0])/2
    move = np.round(capped[0][0]-bid[0], 4)
    tight = ((v3_center-DEF).round(4),(v3_center+DEF).round(4),mw)
    both = ((v3_center+move-DEF).round(4),(v3_center+move+DEF).round(4),mw)
    return {"native":native,"cap5":capped,"daylight14":tight,"combined":both}


@lru_cache(maxsize=None)
def verify_fit(block, digest):
    """Check once per signed model block without loading or refitting its artifact."""
    path = DATA / "v5" / "fits" / block / "model.pkl"
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Registered model bytes differ for {block}")


def grade_day(day):
    """Verify original source hashes, exact accepted order removal and released settlement."""
    r, grid, _, f = source(day)
    verify_fit(r["model"]["block"], r["model"]["model_sha256"])
    if not pd.Timestamp(r["model"]["end_exclusive"]) < pd.Timestamp(r["gate"]):
        raise ValueError("V5 training cutoff reaches the gate")
    if not pd.Timestamp(r["model"]["published"]) <= pd.Timestamp(r["server_after_book"]):
        raise ValueError("V5 fit not published when forecast was sealed")
    path = DATA/f"curves-{day}-{(pd.Timestamp(day)+pd.Timedelta(days=1)).date()}.parquet"
    if not path.exists():
        raise FileNotFoundError("Missing released 60 MW curve")
    with db() as c:
        raw = c.execute("""select data from results where round_id=? and complete=1""",
                        (r["round_id"],)).fetchone()
    if not raw:
        raise FileNotFoundError("Missing settled result")
    accepted = json.loads(raw[0])
    actual = pd.DataFrame(accepted["orders"])
    if accepted.get("voided_by") or len(actual)!=480 or accepted["game_id"]!=r["game_id"]:
        raise ValueError("Invalid official 480-row result")
    actual.index=pd.to_datetime(actual.delivery_utc,utc=True)
    tape=pd.read_parquet(path).groupby("delivery_utc")
    caps = r["order_constraints"]
    floor, ceiling = caps["price_floor_eur_mwh"],caps["price_cap_eur_mwh"]
    rows=[]
    for h,p in plans(r,grid,f).items():
        own=actual.loc[[h]]
        residual=strip(tape.get_group(h),own)
        settlement, official_price=own[["realised_price_eur_mwh","day_ahead_price_eur_mwh"]].iloc[0]
        official_pos=own.energy_mwh.sum()
        official_cash=own.pnl_eur.sum()
        if abs(official_cash-official_pos*(settlement-official_price))>.01:
            raise ValueError("Official cash does not match the cleared position")
        row={"time":h,"day":day,"official":official_cash,"official_pos":official_pos}
        for name,(bid,ask,mw) in books(p["native"],p["cap5"],h.hour).items():
            if bid.max()>=ask.min() or bid.min()<floor or ask.max()>ceiling:
                raise ValueError("Combined output violates the original quote bounds")
            price,buy,sell=clear_many(*residual,bid,mw,ask,mw)
            row[name]=(buy-sell)*(settlement-price)
            row[name+"_net"]=buy-sell
            row[name+"_mwh"]=buy+sell
        rows.append(row)
    return rows


def summary(hourly, end):
    """Measure downside and separate changed-position costs from the archive-style charge."""
    windows=(("early","2025-07-31","2025-09-30"),("middle","2025-10-01","2025-12-13"),
             ("recent25","2025-12-14","2025-12-30"),("January","2025-12-31",end))
    for label,a,b in windows:
        z=hourly[hourly.day.between(a,b)]
        if z.empty:
            continue
        print(label,len(z.day.unique()),"interaction",round((z.combined-z.cap5-z.daylight14+z.native).sum(),2))
        for k in RULES:
            cash=z[k].groupby(z.day).sum()
            edge=z[k]-z.native
            dx=(z[k+"_net"]-z.native_net).abs()
            daily=edge.groupby(z.day).sum()
            stress=(edge-5*dx).groupby(z.day).sum()
            # This illustrative feedback perturbs the released settlement from actual exposure.
            shift=.0187*(z[k+"_net"]*(z[k+"_net"]-z.official_pos)
                        -z.native_net*(z.native_net-z.official_pos))
            archive=(edge-5*(z[k+"_mwh"]-z.native_mwh)-shift).sum()
            equity=np.r_[0.,cash.cumsum()]
            print(k,round(cash.sum(),2),"edge",round(edge.sum(),2),"ex2",round(daily.sum()-daily.nlargest(2).sum(),2),
                  "fee5",round(stress.sum(),2),"fee5_ex2",round(stress.sum()-stress.nlargest(2).sum(),2),
                  "fee15",round(edge.sum()-15*dx.sum(),2),"archive_style",round(archive,2),
                  "worst",round(cash.min(),2),"drawdown",round((np.maximum.accumulate(equity)-equity).max(),2),
                  "changed_mwh",round(dx.sum(),2),flush=True)


def peers(frame, output, end):
    """Compare full matched releases with official named peers on the same noon endpoints."""
    board=marks()
    rows=[]
    for stop in board.index:
        start=stop-pd.Timedelta(days=1)
        if start not in board.index:
            continue
        z=frame.reindex(pd.date_range(start,stop,inclusive="left",freq="h"))
        if z.native.isna().any():
            continue
        actual=board.loc[stop]-board.loc[start]
        amounts=z[[*RULES,"official"]].sum()
        if abs(amounts.official-actual[TEAMS[0]])>3:
            raise ValueError("Official result does not reconcile to public change")
        rows.append({"cutoff":stop,**amounts.to_dict(),**actual[TEAMS[1:]].to_dict()})
    out=pd.DataFrame(rows)
    out.to_csv(output/"peers.csv",index=False)
    for a,b in (("2025-10-01","2025-12-13"),("2025-12-14","2025-12-30"),("2026-01-01",end)):
        z=out[out.cutoff.dt.strftime("%Y-%m-%d").between(a,b)]
        amounts=z.select_dtypes("number").sum()
        print(a,b,"matched",len(z),amounts.round(2).to_dict(),"combined margins",
              (amounts.combined-amounts[TEAMS[1:]]).round(2).to_dict(),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--end",required=True)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    rows=[]
    for day in pd.date_range("2025-07-31",a.end).strftime("%Y-%m-%d"):
        try:rows.extend(grade_day(day))
        except (OSError,ValueError,KeyError,IndexError) as e:print("Unavailable",day,e,flush=True)
    frame=pd.DataFrame(rows).set_index("time").sort_index()
    frame.to_parquet(a.output/"hourly.parquet")
    summary(frame,a.end)
    peers(frame,a.output,a.end)
