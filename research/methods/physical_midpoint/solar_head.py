"""Recover the frozen physical model's midday solar predictions on the three specified dates."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from solar_misses import HERE,DATES
sys.path.insert(0,str(HERE.parent/"thermal_gate"))
from physical import phys_forecast,gates,load_model,v
from candidate import DAY,HOUR,ROOT

def compare():
    model=load_model("physical.pkl")
    h,_=gates(); rows=[]
    for key in DATES:
        day=pd.Timestamp(key,tz="UTC")
        ctx=h[(h.index>=day-45*DAY)&(h.index<day)].copy()
        ctx.loc[ctx.index>=day-12*HOUR,[v.SETTLE,"demand_mw","wind_mw","solar_mw","thermal_available_mw"]]=np.nan
        ev=h.loc[key]
        with threadpool_limits(limits=1):
            _,sp,err=phys_forecast(ev,ctx,model)
        captured=ROOT/f"forward-{key}.parquet"
        paper=pd.read_parquet(captured) if captured.exists() else pd.read_parquet(ROOT/"physical-reconstructed.parquet").loc[key]
        midday=(ev.index.hour>=9)&(ev.index.hour<=14)
        actual=ev.solar_mw-v._da_weighted(ev,"solar")[0]
        rows.append(dict(day=key,solar_error_pred_mw=err.solar[midday].mean(),solar_error_actual_mw=actual[midday].mean(),
            physical_spread_mean=paper.sp2physical[midday].mean(),max_spread_reconstruction_difference=max(abs(sp-paper.sp2physical))))
    pd.DataFrame(rows).to_csv(HERE/"solar-model-errors.csv",index=False)

if __name__=="__main__":compare()
