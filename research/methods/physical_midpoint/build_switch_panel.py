"""Rebuild gate metrics and paired exact-curve policy returns for the frozen switching study."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
import sqlite3
import sys

import numpy as np
import pandas as pd

from capture import HERE, STATE
sys.path.insert(0,str(HERE.parent/"thermal_gate"))
from auction import clear_book,remove_team

def pinned_limits(result):
    orders=result["orders"]
    if len(orders)!=48:return None
    if any(o["volume_mw"]!=20 for o in orders):
        rid=result["round_id"]
        files=list((STATE/"trials").glob(f"*/**/{rid}.json"))
        matches=[json.loads(f.read_text()) for f in files]
        src=next((s for s in matches if s.get("round_id")==rid and (s.get("full_v3") or s.get("orders"))),None)
        if src is None:return None
        orders=src.get("full_v3",src.get("orders",[]))
    if len(orders)!=48:return None
    o=pd.DataFrame(orders)
    o["delivery_utc"]=pd.to_datetime(o.delivery_utc,utc=True)
    return o.pivot(index="delivery_utc",columns="side",values="price_eur_mwh").add_prefix("v3_")

def build(folder,start="2025-04-12",end="2025-06-09",save=True):
    """Re-clear full UTC days in [start, end) and optionally update the original switch study files."""
    start=pd.Timestamp(start,tz="UTC");end=pd.Timestamp(end,tz="UTC")
    early=folder/"physical-reconstructed.parquet";clears=folder/"reconstructed.parquet"
    original=pd.read_parquet(early)[["phys_buy","phys_sell","sp2physical"]].join(pd.read_parquet(clears)[["sp4"]])
    columns=original.columns.tolist()
    pieces=[original];sources=[(f.name,sha256(f.read_bytes()).hexdigest()) for f in (early,clears)]
    for file in sorted(folder.glob("forward-*.parquet")):
        if file.stem[8:]>=str(end.date()):continue
        receipt=file.with_suffix(".json")
        if not receipt.exists():continue
        proof=json.loads(receipt.read_text());value=sha256(file.read_bytes()).hexdigest()
        if value!=proof["price_sha256"] or pd.Timestamp(proof["server_after_book"])>=pd.Timestamp(proof["deadline"]):
            raise ValueError(file.name)
        part=pd.read_parquet(file)
        if set(columns).issubset(part.columns):
            pieces.append(part[columns]);sources.append((file.name,value))
    phys=pd.concat(pieces)
    if not phys.index.is_unique:raise ValueError("duplicate physical day")
    with sqlite3.connect((STATE/"ledger.sqlite3").as_uri()+"?mode=ro",uri=True) as db:
        markets=pd.read_sql_query("select delivery_utc,outlook_json from live_market where delivery_day>=? and delivery_day<? and voided_by is null",db,params=(str(start.date()),str(end.date())))
        outcomes=[json.loads(v) for v, in db.execute("select data from results where complete=1")]
    wx=pd.DataFrame([json.loads(v) for v in markets.outlook_json],index=pd.to_datetime(markets.delivery_utc,utc=True))
    providers=pd.DataFrame({p:wx[f"load_forecaster_{p}"]-wx[f"wind_forecaster_{p}"]-wx[f"solar_forecaster_{p}"] for p in range(1,5)})
    avg=providers.mean(axis=1).sort_index()
    weather=pd.DataFrame({"uncertainty":providers.std(axis=1),"ramp":avg.groupby(avg.index.normalize()).diff().abs()})
    first=weather.index.hour==0
    weather.loc[first,"ramp"]=avg.groupby(avg.index.normalize()).diff(-1).abs().reindex(weather.index[first])
    own={};v3=[]
    for obj in outcomes:
        if obj.get("voided_by") or not obj["score"]["pnl_complete"] or not obj["orders"]:continue
        o=pd.DataFrame(obj["orders"]);o["delivery_utc"]=pd.to_datetime(o.delivery_utc,utc=True)
        if not (start<=o.delivery_utc.iloc[0]<end):continue
        ref=pinned_limits(obj)
        if ref is None:continue
        v3.append(ref)
        own.update({t:rows.set_index("side") for t,rows in o.groupby("delivery_utc")})
    panel=phys.join(pd.concat(v3),how="inner").join(weather)
    panel["pricegap"]=abs(panel.phys_buy+panel.phys_sell-panel.v3_buy-panel.v3_sell)/2
    panel["headgap"]=abs(panel.sp2physical-panel.sp4)
    rows=[]
    for file in sorted(folder.glob("curves-*.parquet")):
        day=file.name[7:17]
        if not str(start.date())<=day<str(end.date()):continue
        c=pd.read_parquet(file)
        if not c.delivery_utc.isin(panel.index).any():continue
        sources.append((file.name,sha256(file.read_bytes()).hexdigest()))
        for t,g in c.groupby("delivery_utc"):
            if t not in panel.index:continue
            r=panel.loc[t];o=own[t];b=o.loc["buy"];s=o.loc["sell"]
            try:
                curve=remove_team(*g[["price_eur_mwh","cumulative_supply_mw","cumulative_demand_mw"]].to_numpy().T,b,s,b.day_ahead_price_eur_mwh)
            except ValueError:continue
            one=dict(delivery_utc=t,**r.to_dict())
            for name,bid,ask in (("v3",r.v3_buy,r.v3_sell),("physical",r.phys_buy,r.phys_sell),("mid",(r.v3_buy+r.phys_buy)/2,(r.v3_sell+r.phys_sell)/2)):
                px,buy,sell=clear_book(*curve,round(bid,4),20,round(ask,4),20)
                one[name]=(buy-sell)*(b.realised_price_eur_mwh-px)
                one[name+"_mwh"]=buy-sell
            rows.append(one)
    f=pd.DataFrame(rows).set_index("delivery_utc").sort_index()
    f=f[f.groupby(f.index.normalize()).v3.transform("count").eq(24)]
    if save:
        f.to_parquet(HERE/"switch-panel.parquet")
        pd.DataFrame(sources,columns=["file","sha256"]).to_csv(HERE/"switch-source-hashes.csv",index=False)
    print("Complete days",len(f)//24,"range",f.index.min(),f.index.max())
    return f

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--source",type=Path,default=Path("/private/tmp/sfh-thermal-gate"));a=p.parse_args();build(a.source)
