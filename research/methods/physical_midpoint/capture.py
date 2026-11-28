"""Save midpoint paper limits between normal V3 and the frozen physical model before the live deadline."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import time

import numpy as np
import pandas as pd
from sfhackathon import connect

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"thermal_gate"))
from book import physical_orders

STATE=Path.home()/".local/state/sfhackathon/live"
def accepted_v3(round_id,deadline):
    """Read the normal accepted row or an already recorded full-cap shadow for a mixed trial."""
    with sqlite3.connect((STATE/"ledger.sqlite3").as_uri()+"?mode=ro",uri=True) as db:
        row=db.execute("select payload,evidence from rounds where state='accepted' and round_id=?",(round_id,)).fetchone()
        trial=db.execute("select trial_id from trial_rounds where round_id=?",(round_id,)).fetchone()
    if not row:return None
    payload,evidence=map(json.loads,row)
    if str(evidence["round_id"])!=round_id or pd.Timestamp(evidence["accepted_at"])>=deadline:return None
    orders=payload["orders"]
    kind="accepted V3"
    proof={"accepted_at":str(evidence["accepted_at"]),"round_id":round_id}
    if trial or len(orders)!=48 or any(o["volume_mw"]!=20 for o in orders):
        matches=list((STATE/"trials").glob(f"*/**/{round_id}.json"))
        for file in matches:
            source=json.loads(file.read_text())
            captured=source.get("captured")
            if (str(source.get("round_id"))==round_id and source.get("full_v3") and captured
                    and pd.Timestamp(captured)<=pd.Timestamp(evidence["accepted_at"]) and pd.Timestamp(captured)<deadline):
                orders=source["full_v3"]
                proof.update(captured=captured,shadow_sha256=sha256(file.read_bytes()).hexdigest())
                kind="precommit V3 shadow"
                break
        else:return None
    if len(orders)!=48 or any(o["volume_mw"]!=20 for o in orders):return None
    f=pd.DataFrame(orders);f["delivery_utc"]=pd.to_datetime(f.delivery_utc,utc=True)
    v=f.pivot(index="delivery_utc",columns="side",values="price_eur_mwh").add_prefix("v3_")
    # Normal pinned V3 places one row on either side of fair at +/- 4.5 EUR/MWh.
    # A clipped extremal row can legitimately have a narrower width.
    width=v.v3_sell-v.v3_buy
    regular=(width-9.).abs()<=.00011
    clamped=v.v3_buy.eq(-500.)|v.v3_sell.eq(1200.)
    if not (regular|clamped).all():return None
    return v,proof,kind

def capture(directory,count,daytime=False):
    """Record consecutive eligible round-matched 20 MW books and timestamp them after saving."""
    dest=(HERE/"daytime" if daytime else HERE)/"receipts";dest.mkdir(parents=True,exist_ok=True)
    while len(list(dest.glob("receipt-*.json")))<count:
        source=max(directory.glob("forward-????-??-??.json"),default=None)
        if not source:time.sleep(2);continue
        r=json.loads(source.read_text());day=r["delivery_day"];rid=r["round_id"]
        deadline=pd.Timestamp(r["deadline"]);receipt=dest/f"receipt-{day}.json"
        remaining=(deadline-pd.Timestamp.now(tz="UTC")).total_seconds()
        if receipt.exists() or remaining<=1:
            time.sleep(min(4.,max(1.,remaining+2)));continue
        pre=accepted_v3(rid,deadline)
        if pre is None:time.sleep(1);continue
        with connect(max_retries=0) as c:
            s=c.get_game_status();cur=s["current_round"]
            if str(cur["id"])!=rid or cur["state"]!="open" or pd.Timestamp(s["server_time"])>=deadline:
                time.sleep(2);continue
            brief=c.get_round_brief(cur["id"])
            frozen=physical_orders(s,brief,directory,20)
            v,proof,kind=pre
            grid=pd.DatetimeIndex(pd.to_datetime(brief["products"],utc=True))
            if not v.index.equals(grid):raise ValueError("V3 and active products differ")
            v=v.copy()
            v["physical_buy"]=[o.price_eur_mwh for o in frozen if o.side=="buy"]
            v["physical_sell"]=[o.price_eur_mwh for o in frozen if o.side=="sell"]
            for side in ("buy","sell"):
                v["mid_"+side]=((v["v3_"+side]+v["physical_"+side])/2).round(4)
                if daytime:
                    active=(v.index.hour>=6)&(v.index.hour<18)
                    v["daytime_"+side]=v["mid_"+side].where(active,v["v3_"+side])
            if not np.isfinite(v.to_numpy()).all() or (v.mid_buy>=v.mid_sell).any():raise ValueError("invalid midpoint limits")
            v["mw_per_side"]=20.
            path=dest/f"book-{day}.parquet";v.to_parquet(path)
            if kind=="precommit V3 shadow":
                candidates=(STATE/"trials").glob(f"**/{rid}.json")
                shadow=next(f for f in candidates if sha256(f.read_bytes()).hexdigest()==proof["shadow_sha256"])
                shutil.copyfile(shadow,dest/f"v3-shadow-{day}.json")
            shutil.copyfile(source,dest/f"physical-{day}.json")
            shutil.copyfile(source.with_suffix(".parquet"),dest/f"physical-{day}.parquet")
            post=c.get_game_status()
            if (str(post["current_round"]["id"])!=rid or post["current_round"]["state"]!="open"
                    or pd.Timestamp(post["server_time"])>=deadline):continue
            info=dict(day=day,round_id=rid,game_id=str(s["game"]["id"]),gate=r["gate"],deadline=r["deadline"],
                server_before=str(s["server_time"]),server_after_save=str(post["server_time"]),history_revision=s["game"]["history_revision"],
                book_sha256=sha256(path.read_bytes()).hexdigest(),physical_sha256=r["price_sha256"],v3_source=kind,v3_proof=proof,
                order_constraints=brief["order_constraints"],model_sha256=r["model_sha256"],phys_sha256=r["phys_sha256"])
            if daytime:
                info["policy"]="06:00–17:59 UTC midpoint; all other products V3; 20 MW per side"
            receipt.write_text(json.dumps(info,default=str,indent=2))
            print(day,rid,kind,(deadline-pd.Timestamp(post["server_time"])).total_seconds(),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--source",type=Path,default=Path("/private/tmp/sfh-thermal-gate"));p.add_argument("--count",type=int,default=12);p.add_argument("--daytime",action="store_true");a=p.parse_args();capture(a.source,a.count,a.daytime)
