"""Record the frozen July V3 sizing decision before each official deadline, without placing orders."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import time
import numpy as np
import pandas as pd
from sfhackathon import connect
from sf_hackathon_client import APIError
from capture import accepted_v3
from frozen import ARTIFACTS

SPEC="5ace9f8e03d47d376a271f0bb3fd0bd9946e9cf5"
DATES=[str(d.date()) for d in pd.date_range("2025-07-13","2025-07-24")]

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def store(path,data):
    pending=path.with_suffix(".pending")
    pending.write_text(json.dumps(data,indent=2,allow_nan=False,default=str))
    pending.replace(path)

def capture(folder):
    """Persist source-verified V3 price and MW decisions and attest saved book bytes with a server timestamp."""
    dest=folder/"directional-size"; dest.mkdir(exist_ok=True)
    while True:
        pending=[d for d in DATES if not (dest/f"{d}.json").exists()]
        if not pending:return
        day=pending[0];source=folder/f"forward-{day}.parquet";meta=source.with_suffix(".json")
        if not meta.exists():time.sleep(1.5);continue
        r=json.loads(meta.read_text());deadline=pd.Timestamp(r["deadline"])
        if pd.Timestamp.now(tz="UTC")>=deadline:raise RuntimeError(f"Missed {day} before deadline")
        if r["model_sha256"]!=ARTIFACTS["model.pkl"] or digest(source)!=r["price_sha256"]:raise ValueError(f"Invalid model/source {day}")
        rid=r["round_id"];v3=accepted_v3(rid,deadline)
        if v3 is None:time.sleep(.5);continue
        limits,proof,kind=v3
        hfile=folder/"gate-inputs"/f"hourly-{day}.parquet"
        if not hfile.exists():time.sleep(.5);continue
        gate=pd.Timestamp(r["gate"])
        hour=pd.Timedelta(hours=1)
        hist=pd.read_parquet(hfile,columns=["day_ahead_price_eur_mwh","realised_price_eur_mwh"])
        trailidx=pd.date_range(gate-24*hour,periods=24,freq="h")
        history=hist.reindex(trailidx)
        diff=history.realised_price_eur_mwh-history.day_ahead_price_eur_mwh
        finite=np.isfinite(diff);n=int(finite.sum());trail=float(diff[finite].mean()) if n else None
        f=pd.read_parquet(source)
        expected=pd.date_range(pd.Timestamp(day,tz="UTC"),periods=24,freq="h")
        if not expected.equals(f.index) or not expected.equals(limits.index):raise ValueError("Unexpected product index")
        present=f.trail.notna()
        if n==24 and not np.allclose(f.loc[present,"trail"],trail,rtol=1e-10,atol=1e-9):raise ValueError("Frozen source disagrees with instrumented gate history")
        with connect(timeout=4,max_retries=0) as c:
            before=c.get_game_status();cur=before["current_round"]; caps=r["order_constraints"]
            if (cur["state"]!="open" or str(cur["id"])!=rid or str(before["game"]["id"])!=r["game_id"]
                    or pd.Timestamp(cur["submission_deadline"])!=deadline or pd.Timestamp(r["server_after_book"])>pd.Timestamp(before["server_time"])):
                raise ValueError("Round mismatch")
            if any(cur["order_limits"][k]!=caps[k] for k in ("max_buy_mw_per_product","max_sell_mw_per_product","max_orders_per_side_per_product")):
                raise ValueError("Active and source constraints disagree")
            if min(caps["max_buy_mw_per_product"],caps["max_sell_mw_per_product"])<20 or caps["max_orders_per_side_per_product"]!=1:
                raise ValueError("Outside registered single row comparison")
            products=[]
            for t,sp4 in f.sp4.items():
                sign=int(np.sign(sp4)) if np.isfinite(sp4) and n==24 and f.at[t,"trail_hours"]==24 and np.isfinite(f.at[t,"trail"]) and np.sign(sp4)==np.sign(trail) else 0
                products.append(dict(delivery_utc=str(t),sp4=float(sp4) if np.isfinite(sp4) else None,direction=sign,
                    buy_price=float(limits.at[t,"v3_buy"]),sell_price=float(limits.at[t,"v3_sell"]),
                    buy_mw=10 if sign<0 else 20,sell_mw=10 if sign>0 else 20,control_mw=15 if sign else 20))
            book=dict(spec_commit=SPEC,delivery_day=day,round_id=rid,game_id=r["game_id"],gate=str(gate),deadline=str(deadline),
                history_revision=before["game"]["history_revision"],model_sha256=r["model_sha256"],source_sha256=digest(source),
                source_receipt_sha256=digest(meta),source_history_sha256=digest(hfile),source_server_after_book=r["server_after_book"],
                v3_source=kind,v3_proof=proof,valid_pairs=n,trail=trail,server_before=str(before["server_time"]),products=products)
            original=dest/f"{day}.book.json";store(original,book)
            after=c.get_game_status();saved=pd.Timestamp(after["server_time"])
            if str(after["current_round"]["id"])!=rid or after["current_round"]["state"]!="open" or saved>=deadline:
                raise RuntimeError(f"Late saved book for {day}")
            store(dest/f"{day}.json",{**book,"book_sha256":digest(original),"server_after_save":str(saved),"margin_seconds":(deadline-saved).total_seconds()})
            print(day,rid,"changed",sum(x["direction"]!=0 for x in products),"margin",(deadline-saved).total_seconds(),flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--source",type=Path,default=Path("/private/tmp/sfh-thermal-gate"))
    args=parser.parse_args()
    while True:
        try:capture(args.source);break
        except APIError as e:
            if e.status_code not in (None,409,429,500,502,503,504):raise
            print("Retry read",e.status_code,e.code,flush=True)
            time.sleep(max(.3,min(2.,e.retry_after or .5)))
        except (ConnectionError,TimeoutError,OSError) as e:
            print(type(e).__name__,flush=True);time.sleep(.5)
