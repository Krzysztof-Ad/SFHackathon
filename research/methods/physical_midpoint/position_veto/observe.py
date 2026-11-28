"""Seal each native-V3 disagreement sizing book and all four preregistered controls before closure."""
from hashlib import sha256
from pathlib import Path
import json
import time
import numpy as np
import pandas as pd
from sfhackathon import connect
from sf_hackathon_client import APIError

HERE=Path(__file__).resolve().parent
DATA=Path("/private/tmp/sfh-thermal-gate")
DEST=DATA/"position-veto"
NATIVE=Path.home()/".local/state/sfhackathon/research/auction-allocation-20261128/phase3-paper"
def digest(file):
    return sha256(file.read_bytes()).hexdigest()

def save(file,obj):
    temp=file.with_suffix(".pending");temp.write_text(json.dumps(obj,indent=2,allow_nan=False,default=str));temp.replace(file)

def run():
    conf=json.loads((HERE/"design.json").read_text());reg=json.loads((HERE/"precommit.json").read_text())
    if digest(HERE/"design.json")!=reg["design_sha256"]:raise ValueError("Request differs from frozen rule")
    DEST.mkdir(exist_ok=True)
    for day in pd.date_range(conf["delivery_start"],conf["delivery_end_inclusive"],tz="UTC"):
        ds=str(day.date());out=DEST/f"{ds}.json"
        if out.exists():continue
        native=NATIVE/f"ladders-{ds}.json";source=DATA/"multirow"/f"centers-{ds}.json"
        while not(native.exists() and source.exists()):time.sleep(.35)
        n=json.loads(native.read_bytes());s=json.loads(source.read_bytes());forecast=source.with_suffix(".parquet")
        rid=s["round_id"];deadline=pd.Timestamp(s["deadline"])
        if pd.Timestamp.now(tz="UTC")>=deadline:raise ValueError(f"Cannot prospectively capture missed {ds}")
        if (n["round_id"]!=rid or n["game_id"]!=s["game_id"] or s["game_id"]!=reg["game_id"] or pd.Timestamp(n["gate"])!=pd.Timestamp(s["gate"])
                or pd.Timestamp(n["logged_deadline"])!=deadline or digest(forecast)!=s["price_sha256"]):raise ValueError("Mismatched forecast and native source")
        fx=pd.read_parquet(forecast);book=pd.DataFrame(n["full_v3"]);book["delivery_utc"]=pd.to_datetime(book.delivery_utc,utc=True)
        grid=pd.date_range(day,periods=24,freq="h");assert fx.index.equals(grid) and sorted(book.delivery_utc.unique())==list(grid)
        if not len(book)==480 or not book.volume_mw.eq(6).all() or not book.groupby(["delivery_utc","side"]).size().eq(10).all():raise ValueError("Not native 60 MW V3")
        decisions=[]
        for t,g in book.groupby("delivery_utc"):
            x=fx.loc[t];signed=6*(int((g.side.eq("buy")&g.price_eur_mwh.ge(x.da)).sum())-int((g.side.eq("sell")&g.price_eur_mwh.le(x.da)).sum()))
            side=int(np.sign(signed));active=bool(side and np.sign(x.sp4)==np.sign(x.sp2physical)==-side)
            b=3 if active and side>0 else 6;sell=3 if active and side<0 else 6
            decisions.append(dict(utc=str(t),gate_da=x.da,sp4=x.sp4,sp2physical=x.sp2physical,predicted_signed_mwh=signed,active=active,
                buy=b,sell=sell,control=4.5 if active else 6,reverse_buy=sell,reverse_sell=b,half=3,full=6))
        with connect(timeout=2.5,max_retries=0) as c:
            u=c.get_game_status()
            if (str(u["current_round"]["id"])!=rid or u["current_round"]["state"]!="open" or pd.Timestamp(s["server_after_book"])>pd.Timestamp(u["server_time"])
                    or pd.Timestamp(n["server_verified_at"])>pd.Timestamp(u["server_time"]) or pd.Timestamp(u["current_round"]["submission_deadline"])!=deadline):
                raise ValueError(f"Not open/same {ds}")
            proof=dict(day=ds,round_id=rid,game_id=s["game_id"],gate=s["gate"],deadline=s["deadline"],design_sha256=reg["design_sha256"],
                      source_sha256=digest(forecast),source_receipt_sha256=digest(source),native_sha256=digest(native),server_before=str(u["server_time"]),
                      full_v3=n["full_v3"],decisions=decisions)
            sealed=DEST/f"{ds}.book.json";save(sealed,proof)
            a=c.get_game_status();stamp=pd.Timestamp(a["server_time"])
            if str(a["current_round"]["id"])!=rid or a["current_round"]["state"]!="open" or stamp>=deadline:raise ValueError("Late gate proof")
            save(out,dict(day=ds,round_id=rid,book_sha256=digest(sealed),server_after=str(stamp),deadline=str(deadline),margin=(deadline-stamp).total_seconds()))
            print(ds,"triggered",sum(x["active"] for x in decisions),"margin",(deadline-stamp).total_seconds(),flush=True)

if __name__=="__main__":
    while True:
        try:run();break
        except APIError as e:
            if e.status_code not in (None,409,429,502,503,504):raise
            time.sleep(min(1.5,e.retry_after or .35))
