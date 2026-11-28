"""Grade the 12 July predeadline size receipts with the organizer curves and team's frozen common replay."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys
import numpy as np
import pandas as pd
from capture import STATE
from directional_capture import DATES,SPEC,digest
from auction import clear_book,remove_team

def grade(folder,module):
    """Verify sealed decisions, re-clear V3/conditional symmetry/direction and output EUR and impact stress."""
    if digest(module)!="16fd3af503e70593dfca24cef34e7439eecefde77eee92fa226fb5fcafdd6ea2":
        raise ValueError("Replayer differs from the pinned da9d786 input")
    sys.path.insert(0,str(module.parent))
    from replay_bid_size import benchmark_hours,cash
    dest=folder/"directional-size"; rows=[]
    for day in DATES:
        receipt=dest/f"{day}.json"
        if not receipt.exists():continue
        r=json.loads(receipt.read_text());sealed=dest/f"{day}.book.json"
        if digest(sealed)!=r["book_sha256"] or r["spec_commit"]!=SPEC or not pd.Timestamp(r["server_before"])<=pd.Timestamp(r["server_after_save"])<pd.Timestamp(r["deadline"]):
            raise ValueError(f"Invalid decision metadata {day}")
        book=json.loads(sealed.read_text())
        if any(r[k]!=v for k,v in book.items()):raise ValueError("Receipt does not match sealed paper limits")
        source=folder/f"forward-{day}.parquet"
        if (digest(source)!=r["source_sha256"] or digest(source.with_suffix(".json"))!=r["source_receipt_sha256"]
                or digest(folder/"gate-inputs"/f"hourly-{day}.parquet")!=r["source_history_sha256"]):raise ValueError("Original source changed")
        with sqlite3.connect((STATE/"ledger.sqlite3").as_uri()+"?mode=ro",uri=True) as db:
            info=db.execute("select complete,history_revision,data from results where round_id=?",(r["round_id"],)).fetchone()
        if not info or not info[0]:continue
        official=json.loads(info[2])
        if official.get("voided_by") or not official["score"]["pnl_complete"]:continue
        if info[1]!=r["history_revision"]:raise ValueError("Different official revision")
        first=pd.Timestamp(day).date();end=first+pd.Timedelta(days=1)
        curves=folder/f"curves-{first}-{end}.parquet"
        if not curves.exists():continue
        choices={pd.Timestamp(p["delivery_utc"]):p for p in book["products"]}
        for hour,grid,bid,ask,buy,sell in benchmark_hours(STATE/"ledger.sqlite3",STATE/"trials",folder,first,end,remove_team):
            decision=choices[hour]
            if bid!=decision["buy_price"] or ask!=decision["sell_price"]:raise ValueError(f"Paper and reference V3 differ {hour}")
            d=decision["direction"];ctrl=decision["control_mw"]
            for name,b,s in (("v3",20,20),("symmetric",ctrl,ctrl),("directional",decision["buy_mw"],decision["sell_mw"])):
                filled,pnl,stress=cash(grid,bid,ask,b,s,buy,sell,clear_book)
                rows.append(dict(day=day,hour=hour,direction=d,model=name,filled=filled,pnl=pnl,feedback=stress))
    if not rows:print("No completed matched curves yet");return
    f=pd.DataFrame(rows);f.to_parquet(dest/"hourly-scores.parquet",index=False)
    daily=f.groupby(["day","model"]).pnl.sum().unstack();daily["vs_v3"]=daily.directional-daily.v3;daily["vs_control"]=daily.directional-daily.symmetric
    daily.to_csv(dest/"daily.csv")
    summary=f.groupby("model")[["filled","pnl","feedback"]].sum()
    for name in summary.index:
        d=daily[name];eq=np.r_[0,d.cumsum()]
        summary.loc[name,"worst_day"]=d.min();summary.loc[name,"drawdown"]=(np.maximum.accumulate(eq)-eq).max()
    summary.to_csv(dest/"summary.csv")
    paired=[]
    for ref in ("v3","symmetric"):
        diff=daily.directional-daily[ref]
        paired.append(dict(reference=ref,n=len(diff),total=diff.sum(),wins=(diff>.01).sum(),ties=(diff.abs()<=.01).sum(),losses=(diff<-.01).sum(),
            best_day=diff.idxmax(),best_eur=diff.max(),worst_day=diff.idxmin(),worst_eur=diff.min(),ex_best_two=diff.sum()-diff.nlargest(2).sum(),
            stressed=summary.at["directional","feedback"]-summary.at[ref,"feedback"]))
    pd.DataFrame(paired).to_csv(dest/"paired.csv",index=False)
    print("TOTAL",len(daily), "changed hours",int(f[f.model.eq("directional")].direction.ne(0).sum()),"directional vs V3/control",daily[["vs_v3","vs_control"]].sum().round(2).to_dict())

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("benchmark_file",type=Path);p.add_argument("--source",type=Path,default=Path("/private/tmp/sfh-thermal-gate"))
    args=p.parse_args();grade(args.source,args.benchmark_file)
