"""Isolate archive training cadence and recent-hour masking on the same complete 2024 days."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from sfhackathon import strategy as v3


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("dated_heads",type=Path)
    p.add_argument("jan_fresh",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    old=pd.concat([pd.read_parquet(a.dated_heads/f"heads-2024-{m}-01.parquet") for m in ("01","07")])
    idx=old.loc[:"2024-12-30"].index
    ref=pd.read_parquet(a.jan_fresh).loc[idx]
    if (old.realised_spread.loc[idx]-ref.spread).abs().max()>1e-8:
        raise ValueError("Clearing or settlement mismatch across archived studies")
    archive=next(f for f in v3.CACHE.iterdir() if (f/"prices_hourly").exists())
    x=v3.indexed(pd.read_parquet(archive/"prices_hourly"))
    x=v3.attach_revisions(v3.attach_commodities(x,v3.load_commodities(archive)),v3.load_revisions(archive))
    xs=pd.DataFrame({"single_fresh":ref.sp_stale,"biannual_stale":old.signal.reindex(idx)},index=idx)
    xs["single_stale"]=xs.biannual_stale
    xs["biannual_fresh"]=xs.single_fresh
    july=pd.Timestamp("2024-07-01",tz="UTC")
    jan=v3.fit_settlement(x[x.index<pd.Timestamp("2024-01-01",tz="UTC")-pd.Timedelta(hours=12)])
    mid=v3.fit_settlement(x[x.index<july-pd.Timedelta(hours=12)])
    half=idx[idx>=july]
    xs.loc[half,"biannual_fresh"]=v3.predict_components(mid,x.loc[half],history_context=x)[1]
    hidden=[v3.SETTLE,"demand_mw","wind_mw","solar_mw","thermal_available_mw"]
    for day in half.normalize().unique():
        target=x.loc[half[half.normalize()==day]]
        ctx=x[x.index<day].tail(504).copy()
        ctx.loc[ctx.index>=day-pd.Timedelta(hours=36),hidden]=np.nan
        xs.loc[target.index,"single_stale"]=v3.predict_components(jan,target,history_context=ctx)[1]
    rows=[]
    for name, sig in xs.items():
        for threshold in (12,15):
            q=sig[sig.abs()>threshold]
            payoff=np.sign(q)*ref.spread.reindex(q.index)
            rows.append(dict(model=name,threshold=threshold,n=len(idx),calls=len(q),
                             buys=(q>0).sum(),sells=(q<0).sum(),hit=(payoff>0).mean(),ev=payoff.mean()))
    pd.DataFrame(rows).to_csv(a.output,index=False,float_format="%.7f")
