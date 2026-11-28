"""Test whether already-published field-wide P&L breadth predicts the next delivery day's mean spread."""
from hashlib import sha256
import argparse
import json
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
PERIODS=(1,3,7)
EMBARGO=(0,1)
OWN="2Good2BeTrue"

def prepare(snapshot_path,thermal,ledger):
    """Join timestamped public snapshots to actual auction-open boundaries and released market hours."""
    data=snapshot_path.read_bytes()
    previous=None;books=[];times=[]
    for line in data.splitlines():
        obj=json.loads(line)
        marks=pd.Series({team:cash for team,rank,cash in obj["entries"] if team!=OWN},dtype=float).sort_index()
        if marks.empty or (previous is not None and marks.equals(previous)):continue
        previous=marks;books.append(marks);times.append(pd.Timestamp(obj["utc"]))
    marks=pd.DataFrame(books,index=pd.DatetimeIndex(times)).sort_index()
    sparse=pd.DataFrame(index=marks.index)
    for w in PERIODS:
        change=marks-marks.shift(w)
        count=change.count(axis=1)
        sparse[f"b{w}"]=change.gt(0).sum(axis=1)/count
        sparse[f"n{w}"]=count
    deadlines={}
    for file in sorted(thermal.glob("forward-*.json")):
        v=json.loads(file.read_text());day=pd.Timestamp(v["delivery_day"],tz="UTC")
        deadlines[day]=pd.Timestamp(v["deadline"])
    with sqlite3.connect(ledger.as_uri()+"?mode=ro",uri=True) as db:
        hours=pd.read_sql_query("select delivery_utc,settlement-day_ahead as spread from live_market where voided_by is null and realised_available=1 and day_ahead is not null and settlement is not null",db)
    hours=hours.set_index(pd.to_datetime(hours.delivery_utc,utc=True)).spread.sort_index()
    rows=[]
    for day,deadline in sorted(deadlines.items()):
        # A prior round's official deadline is the earliest possible opening of this one.
        opening=deadlines.get(day-pd.Timedelta(days=1))
        if opening is None or (deadline-opening).total_seconds()!=60:continue
        gate=day-pd.Timedelta(hours=12)
        delivery=hours.reindex(pd.date_range(day,periods=24,freq="h"))
        if delivery.isna().any():continue
        for lag in EMBARGO:
            cut=opening-pd.Timedelta(seconds=60*lag)
            obs=sparse.loc[sparse.index<cut]
            if obs.empty or obs.iloc[-1].isna().any():continue
            row=dict(target_day=day,opening=opening,release=obs.index[-1],extra_embargo_rounds=lag,spread=delivery.mean(),**obs.iloc[-1].to_dict())
            for w in PERIODS:
                # Each product has ended by the simulated gate (one extra day for the lagged diagnostic).
                end=gate-pd.Timedelta(days=lag)
                window=hours.reindex(pd.date_range(end-pd.Timedelta(days=w),end-pd.Timedelta(hours=1),freq="h"))
                if window.isna().any():break
                row[f"trail{w}"]=window.mean()
            else:rows.append(row)
    panel=pd.DataFrame(rows)
    panel.to_parquet(HERE/"panel.parquet",index=False)
    provenance=dict(snapshot_file=snapshot_path.name,sha256=sha256(data).hexdigest(),snapshot_bytes=len(data),
                    first_snapshot=str(marks.index.min()),last_snapshot=str(marks.index.max()),distinct_peer_releases=len(marks),
                    source="Leaderboard server_time and public released_pnl_eur, excluding our team; official thermal receipt deadlines and released live_market hourly prices")
    (HERE/"source.json").write_text(json.dumps(provenance,indent=2))

def fit(train,features,row):
    """Fit an intercept and the supplied past predictors; return the current day's forecast."""
    x=np.c_[np.ones(len(train)),train[features].to_numpy()]
    return float(np.r_[1.,row[features].to_numpy(dtype=float)]@np.linalg.lstsq(x,train.spread.to_numpy(),rcond=None)[0])

def score():
    """Walk forward with fully released earlier daily labels and the same held-out dates for every window."""
    panel=pd.read_parquet(HERE/"panel.parquet")
    rows=[];assoc=[]
    for lag,table in panel.groupby("extra_embargo_rounds"):
        table=table.sort_values("target_day")
        for w in PERIODS:
            feature=f"b{w}";trail=f"trail{w}"
            for tag,part in [("all",table),("first",table.iloc[:len(table)//2]),("second",table.iloc[len(table)//2:])]:
                assoc.append(dict(extra_embargo_rounds=lag,window=w,sample=tag,n=len(part),
                    breadth_corr=part[feature].corr(part.spread),breadth_rank=part[feature].corr(part.spread,method="spearman"),trail_corr=part[trail].corr(part.spread)))
            for _,r in table.iterrows():
                # At D−1 noon only the whole D−2 and earlier days have finished.
                train=table[table.target_day<=r.target_day-pd.Timedelta(days=2+int(lag))]
                if len(train)<16:continue
                for name,pred in (("past_mean",train.spread.mean()),("plain_trailing",r[trail]),
                                  ("learned_trailing",fit(train,[trail],r)),("breadth",fit(train,[feature],r)),("trailing_plus_breadth",fit(train,[trail,feature],r))):
                    rows.append(dict(day=r.target_day,embargo=lag,window=w,name=name,train_days=len(train),actual=r.spread,pred=pred))
    f=pd.DataFrame(rows)
    common=set.intersection(*(set(g.day) for _,g in f.groupby(["embargo","window","name"])))
    f=f[f.day.isin(common)].copy();f["correct"]=(f.pred>0).eq(f.actual>0);f["abs_error"]=(f.pred-f.actual).abs()
    f.to_parquet(HERE/"forecasts.parquet",index=False)
    assoc=pd.DataFrame(assoc);assoc.to_csv(HERE/"associations.csv",index=False)
    q=f.groupby(["embargo","window","name"]).agg(n=("day","size"),correct=("correct","sum"),mae=("abs_error","mean"),actual_positive=("actual",lambda x:(x>0).sum())).reset_index()
    q.to_csv(HERE/"results.csv",index=False)
    broad=[]
    base=panel[panel.extra_embargo_rounds.eq(0)]
    for sample,case in (("all",base),("walk_forward",base[base.target_day.isin(common)])):
        for name,mask in (("all",case.b1.notna()),("majority",case.b1>.5),("three_quarters",case.b1>=.75),("unanimous",case.b1==1.)):
            selected=case[mask]
            broad.append(dict(sample=sample,condition=name,days=len(selected),next_positive=(selected.spread>0).sum(),next_mean_spread=selected.spread.mean()))
    pd.DataFrame(broad).to_csv(HERE/"field-groups.csv",index=False)
    print(q[q.embargo==0].round(2).to_string(index=False));print(assoc[(assoc.extra_embargo_rounds==0)].round(2).to_string(index=False))
    print("common days",len(common),min(common),max(common))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--refresh",action="store_true");a=p.parse_args()
    if a.refresh:
        state=Path.home()/".local/state/sfhackathon"
        prepare(state/"research/standings.jsonl",Path("/private/tmp/sfh-thermal-gate"),state/"live/ledger.sqlite3")
    score()
