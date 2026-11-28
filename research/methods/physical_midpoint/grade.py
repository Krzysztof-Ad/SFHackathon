"""Reconcile accepted books and grade predeadline 20 MW midpoint limits on released auction curves."""
import argparse
from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
import sys

import numpy as np
import pandas as pd
from sfhackathon import connect
from capture import HERE,STATE
sys.path.insert(0,str(HERE.parent/"thermal_gate"))
from auction import clear_book,remove_team

COLUMNS=["price_eur_mwh","cumulative_supply_mw","cumulative_demand_mw"]

def score(cache,download,daytime=False):
    """Price each saved full-size book on reconciled curves, optionally including the daytime policy."""
    root=HERE/"daytime" if daytime else HERE
    folder=root/"receipts"
    models=("v3","physical","mid","daytime") if daytime else ("v3","physical","mid")
    results=root/"settled";results.mkdir(exist_ok=True)
    rows=[];provenance=[]
    for receipt in sorted(folder.glob("receipt-*.json")):
        proof=json.loads(receipt.read_text());day=proof["day"];rid=proof["round_id"]
        file=folder/f"book-{day}.parquet"
        paper=folder/f"physical-{day}.parquet"
        phys_receipt=json.loads((folder/f"physical-{day}.json").read_text())
        if (sha256(file.read_bytes()).hexdigest()!=proof["book_sha256"] or sha256(paper.read_bytes()).hexdigest()!=proof["physical_sha256"]
                or phys_receipt["round_id"]!=rid or pd.Timestamp(proof["server_after_save"])>=pd.Timestamp(proof["deadline"])):
            raise ValueError(f"Invalid receipt for {day}")
        before=pd.Timestamp(proof["server_before"])
        after=pd.Timestamp(proof["server_after_save"])
        if not (pd.Timestamp(proof["v3_proof"]["accepted_at"])<=before<=after<pd.Timestamp(proof["deadline"])):
            raise ValueError(f"Invalid V3 capture timing on {day}")
        if (proof["game_id"]!=phys_receipt["game_id"] or proof["gate"]!=phys_receipt["gate"] or
                pd.Timestamp(phys_receipt["server_after_book"])>before or
                pd.Timestamp(phys_receipt["deadline"])!=pd.Timestamp(proof["deadline"]) or
                phys_receipt["price_sha256"]!=proof["physical_sha256"] or
                any(proof[k]!=phys_receipt[k] for k in ("model_sha256","phys_sha256"))):
            raise ValueError(f"Physical gate proof mismatch {day}")
        book=pd.read_parquet(file);phys=pd.read_parquet(paper)
        expected=pd.date_range(pd.Timestamp(day,tz="UTC"),periods=24,freq="h")
        if not book.index.equals(expected) or not book.mw_per_side.eq(20).all():
            raise ValueError(f"Invalid product grid or size {day}")
        for side in ("buy","sell"):
            if not book["physical_"+side].equals(phys["phys_"+side]):raise ValueError(f"Physical source mismatch {day}")
            if not book["mid_"+side].equals(((book["v3_"+side]+book["physical_"+side])/2).round(4)):raise ValueError(f"Midpoint mismatch {day}")
            if daytime:
                active=(expected.hour>=6)&(expected.hour<18)
                target=book["mid_"+side].where(active,book["v3_"+side])
                if not book["daytime_"+side].equals(target):raise ValueError(f"Daytime rule mismatch {day}")
        own_path=results/f"orders-{day}.parquet"
        if not own_path.exists():
            with sqlite3.connect((STATE/"ledger.sqlite3").as_uri()+"?mode=ro",uri=True) as db:
                record=db.execute("select complete,history_revision,data from results where round_id=?",(rid,)).fetchone()
            if not record or not record[0]:continue
            obj=json.loads(record[2])
            if obj.get("voided_by"):continue
            if obj["round_id"]!=rid or record[1]!=proof["history_revision"]:raise ValueError(f"Round or revision mismatch {day}")
            if not obj["score"]["pnl_complete"]:continue
            orders=pd.DataFrame(obj["orders"])
            if len(orders)!=48 or not orders.pnl_available.all():raise ValueError(f"Incomplete official results for {day}")
            cols=["delivery_utc","side","price_eur_mwh","volume_mw","filled_mw","day_ahead_price_eur_mwh","realised_price_eur_mwh","pnl_eur"]
            orders=orders[cols];orders["delivery_utc"]=pd.to_datetime(orders.delivery_utc,utc=True);orders.to_parquet(own_path,index=False)
        own=pd.read_parquet(own_path)
        if proof["v3_source"]=="accepted V3":
            recorded=own.pivot(index="delivery_utc",columns="side",values="price_eur_mwh")
            if any(not book["v3_"+side].equals(recorded[side]) for side in ("buy","sell")) or not own.volume_mw.eq(20).all():raise ValueError(f"Submitted V3 proof mismatch on {day}")
        else:
            v=proof["v3_proof"];shadow_path=folder/f"v3-shadow-{day}.json"
            if not shadow_path.exists():
                for candidate in (STATE/"trials").glob(f"**/{rid}.json"):
                    if sha256(candidate.read_bytes()).hexdigest()==v["shadow_sha256"]:
                        shutil.copyfile(candidate,shadow_path);break
            if not shadow_path.exists() or sha256(shadow_path.read_bytes()).hexdigest()!=v["shadow_sha256"]:raise ValueError("Missing exact precommit shadow")
            shadow=json.loads(shadow_path.read_text())
            if not pd.Timestamp(shadow["captured"])<=pd.Timestamp(v["accepted_at"])<pd.Timestamp(proof["deadline"]):raise ValueError("Late V3 shadow")
            full=pd.DataFrame(shadow["full_v3"])
            full["delivery_utc"]=pd.to_datetime(full.delivery_utc,utc=True)
            full=full.pivot(index="delivery_utc",columns="side",values="price_eur_mwh")
            if any(not book["v3_"+side].equals(full[side]) for side in ("buy","sell")):raise ValueError("V3 shadow prices changed")
        curve_path=results/f"curves-{day}.parquet"
        if not curve_path.exists():
            end=(pd.Timestamp(day).date()+timedelta(days=1))
            available=cache/f"curves-{day}-{end}.parquet"
            if available.exists():shutil.copyfile(available,curve_path)
            elif download:
                with connect(max_retries=0) as client:
                    view=client.get_day_ahead_curves(delivery_from=pd.Timestamp(day).date(),delivery_to=end)
                if not view["days"][0]["available"]:continue
                cs=pd.concat([pd.DataFrame({k:x[k] for k in COLUMNS}).assign(delivery_utc=pd.Timestamp(x["delivery_start"])) for x in view["products"]])
                cs.to_parquet(curve_path,index=False)
            else:continue
        curves=pd.read_parquet(curve_path)
        if set(curves.delivery_utc)!=set(book.index):raise ValueError("Curve products differ from the paper book")
        for t,g in curves.groupby("delivery_utc"):
            a=own[own.delivery_utc.eq(t)].set_index("side")
            buy=a.loc["buy"];sell=a.loc["sell"]
            curve=remove_team(*g[COLUMNS].to_numpy().T,buy,sell,buy.day_ahead_price_eur_mwh)
            result=dict(delivery_utc=t,day=day,round_id=rid,actual_eur=a.pnl_eur.sum(),actual_mwh=buy.filled_mw-sell.filled_mw,
                clearing=buy.day_ahead_price_eur_mwh,settlement=buy.realised_price_eur_mwh,v3_source=proof["v3_source"])
            for name in models:
                price,b,s=clear_book(*curve,book.at[t,name+"_buy"],20,book.at[t,name+"_sell"],20)
                result[name+"_entry"]=price;result[name+"_net"]=b-s;result[name+"_gross"]=b+s
                result[name+"_cash"]=(b-s)*(buy.realised_price_eur_mwh-price)
            rows.append(result)
        provenance.append(dict(day=day,round_id=rid,margin_s=(pd.Timestamp(proof["deadline"])-pd.Timestamp(proof["server_after_save"])).total_seconds(),
            v3_source=proof["v3_source"],curve_sha256=sha256(curve_path.read_bytes()).hexdigest(),v3_result_sha256=sha256(own_path.read_bytes()).hexdigest(),book_sha256=proof["book_sha256"]))
    if not rows:print("Waiting for first complete official day");return
    hourly=pd.DataFrame(rows)
    hourly.to_parquet(root/"hourly.parquet",index=False)
    daily=hourly.groupby("day")[["actual_eur",*[n+s for n in models for s in ("_cash","_gross")]]].sum()
    daily["mid_vs_v3"]=daily.mid_cash-daily.v3_cash
    daily["mid_vs_physical"]=daily.mid_cash-daily.physical_cash
    if daytime:
        daily["daytime_vs_v3"]=daily.daytime_cash-daily.v3_cash
        daily["daytime_vs_mid"]=daily.daytime_cash-daily.mid_cash
    daily.to_csv(root/"daily.csv")
    pd.DataFrame(provenance).to_csv(root/"source-hashes.csv",index=False)
    print(daily[["v3_cash","physical_cash","mid_cash","mid_vs_v3"]].round().to_string())
    print("TOTAL",len(daily),len(hourly),daily.sum().round(2).to_dict())

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--cache",type=Path,default=Path("/private/tmp/sfh-thermal-gate"));p.add_argument("--download",action="store_true");p.add_argument("--daytime",action="store_true");a=p.parse_args();score(a.cache,a.download,a.daytime)
