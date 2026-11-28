"""Grade the sealed disagreement-veto books and preregistered adverse controls on official curves."""
import argparse,json,sqlite3,sys,time
from pathlib import Path
import numpy as np,pandas as pd
from observe import DATA,DEST,HERE,NATIVE,digest
sys.path.insert(0,str(HERE.parent))
from grade_live_ladder import curve_file
STATE=Path.home()/".local/state/sfhackathon/live"
MODELS={"full":("full","full"),"veto":("buy","sell"),"balanced":("control","control"),"reverse":("reverse_buy","reverse_sell"),"half":("half","half")}

def one(file,a):
    receipt=json.loads(file.read_text());ds=receipt["day"];saved=DEST/f"{ds}.book.json";r=json.loads(saved.read_text());day=pd.Timestamp(ds,tz="UTC")
    src=DATA/"multirow"/f"centers-{ds}.parquet"
    if (digest(saved)!=receipt["book_sha256"] or digest(HERE/"design.json")!=r["design_sha256"] or digest(src)!=r["source_sha256"]
            or digest(NATIVE/f"ladders-{ds}.json")!=r["native_sha256"] or not pd.Timestamp(r["server_before"])<=pd.Timestamp(receipt["server_after"])<pd.Timestamp(r["deadline"])):
        raise ValueError("Original open-book sources changed")
    with sqlite3.connect((STATE/"ledger.sqlite3").as_uri()+"?mode=ro",uri=True) as db:
        rec=db.execute("select r.payload,r.evidence,s.complete,s.data from rounds r left join results s using(round_id) where r.round_id=?",(r["round_id"],)).fetchone()
    if not rec or not rec[2]:return None
    req,ack,o=map(json.loads,[rec[0],rec[1],rec[3]])
    if o.get("voided_by") or not o["score"]["pnl_complete"]:return None
    actual=a.order_frame(o["orders"]);base=a.order_frame(r["full_v3"])
    if a.keys(actual)!=a.keys(a.order_frame(req["orders"])) or o["revision"]!=ack["revision"]:raise ValueError("Wrong accepted book")
    fpath=curve_file(day,DATA,DEST,a)
    if fpath is None:return None
    curves=pd.read_parquet(fpath).groupby("delivery_utc");fx=pd.read_parquet(src);rows=[]
    for choice in r["decisions"]:
        t=pd.Timestamp(choice["utc"]);g=actual[actual.delivery_utc.eq(t)];orig=base[base.delivery_utc.eq(t)];b,s,bv,sv=a.arrays(orig)
        signal=fx.loc[t];q=bv[b>=signal.da].sum()-sv[s<=signal.da].sum();side=np.sign(q)
        triggered=bool(side and np.sign(signal.sp4)==np.sign(signal.sp2physical)==-side)
        if triggered!=choice["active"] or q!=choice["predicted_signed_mwh"]:raise ValueError("Signal replay mismatch")
        expected=(3 if triggered and side>0 else 6,3 if triggered and side<0 else 6)
        if (choice["buy"],choice["sell"])!=expected or choice["control"]!=(4.5 if triggered else 6) or (choice["reverse_buy"],choice["reverse_sell"])!=expected[::-1] or choice["half"]!=3 or choice["full"]!=6:raise ValueError("Sealed size disagrees with design")
        market=a.normalize_prices(*curves.get_group(t)[a.CURVES].to_numpy().T);fills=g.groupby("side").filled_mw.sum();px=g.day_ahead_price_eur_mwh.iloc[0];stl=g.realised_price_eur_mwh.iloc[0];net0=fills.buy-fills.sell
        rem,_=a.validate_reinsertion(market,a.arrays(g),px,(fills.buy,fills.sell));isbase=(a.keys(g)==a.keys(orig))
        for name,(k1,k2) in MODELS.items():
            ab,as_=choice[k1],choice[k2]
            if ab==as_==6 and isbase:rp=px;buy=fills.buy;sell=fills.sell;low=high=g.pnl_eur.sum();pnl=low
            else:
                rp,(buy,bu),(sell,su)=a.fill_bounds(rem,(b,s,bv*(ab/6),sv*(as_/6)))
                low,high=sorted(((buy-su)*(stl-rp),(bu-sell)*(stl-rp)));pnl=(buy-sell)*(stl-rp)
            net=buy-sell;gross=buy+sell
            rows.append(dict(day=ds,utc=t,model=name,pnl=pnl,lo=low,hi=high,gross=gross,net=net,feedback=pnl-.0187*net*(net-net0),
                             s5=pnl-5*gross,s15=pnl-15*gross,active=triggered,predicted_side=side,source=r["round_id"]))
    return pd.DataFrame(rows)

def grade(a):
    chunks=[]
    for f in sorted(DEST.glob("2025-??-??.json")):
        day=f.stem;out=DEST/f"grade-{day}.parquet"
        if not out.exists():
            z=one(f,a)
            if z is None:continue
            z.to_parquet(out,index=False)
        chunks.append(pd.read_parquet(out))
    if not chunks:return 0
    f=pd.concat(chunks);daily=f.groupby(["day","model"]).pnl.sum().unstack();daily.to_csv(DEST/"daily.csv")
    totals=f.groupby("model")[["pnl","gross","feedback","s5","s15","lo","hi"]].sum();rows=[]
    for name in MODELS:
        d=daily[name];eq=np.r_[0.,d.cumsum()];totals.loc[name,"worst_day"]=d.min();totals.loc[name,"drawdown"]=(np.maximum.accumulate(eq)-eq).max()
        if name!="veto":
            delta=daily.veto-d
            paired=dict(reference=name,days=len(d),lift=delta.sum(),win=(delta>.01).sum(),tie=(delta.abs()<=.01).sum(),loss=(delta<-.01).sum(),best=delta.max(),worst=delta.min(),ex_best_two=delta.sum()-delta.nlargest(2).sum())
            for field in ("feedback","s5","s15"):paired[field]=totals.at["veto",field]-totals.at[name,field]
            rows.append(paired)
    totals.to_csv(DEST/"summary.csv");pd.DataFrame(rows).to_csv(DEST/"paired.csv",index=False)
    print("Days",len(daily),"hours triggered",f[f.model.eq("veto")].active.sum(),"EUR",totals.pnl.round().to_dict(),flush=True);return len(daily)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("auction_source",type=Path);p.add_argument("--watch",action="store_true");args=p.parse_args()
    sys.path.insert(0,str(args.auction_source/"research/methods"));import score_wider_phase as auction
    while True:
        n=grade(auction)
        if not args.watch or n==12:break
        time.sleep(5)
