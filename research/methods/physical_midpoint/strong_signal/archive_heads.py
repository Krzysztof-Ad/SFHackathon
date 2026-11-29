"""Rebuild the pinned native DA and spread heads for both frozen 2024 half-year models."""
from pathlib import Path
import os,sys
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

HERE=Path(__file__).resolve().parent
SUITE=Path(os.environ.get('SFH_THERMAL_METHODS','/private/tmp/sfh-thermal-source/research/methods/thermal_gate'))
sys.path.insert(0,str(SUITE))
from frozen import pinned_strategy
s=pinned_strategy('v3')
cache=next(s.CACHE.glob('*/manifest.json')).parent
root=Path('/private/tmp/sfh-thermal-gate/strong-signal')
root.mkdir(exist_ok=True)
h=s.indexed(pd.read_parquet(cache/'prices_hourly'))
h=s.attach_revisions(s.attach_commodities(h,s.load_commodities(cache)),pd.read_parquet(cache/'revisions_hourly_v3.parquet'))
ref=pd.read_parquet(HERE.parent/'buffer180/archive-v3.parquet').set_index('delivery_utc')
ref.index=pd.to_datetime(ref.index,utc=True)
masked=[s.SETTLE,'demand_mw','wind_mw','solar_mw','thermal_available_mw']

with threadpool_limits(limits=1):
    for first,last in [('2024-01-01','2024-07-01'),('2024-07-01','2025-01-01')]:
        start=pd.Timestamp(first,tz='UTC')
        mod=s.fit_settlement(h[h.index<start-pd.Timedelta(hours=12)])
        out=[]
        for day in pd.date_range(start,pd.Timestamp(last,tz='UTC'),inclusive='left'):
            query=h[h.index.normalize()==day]
            ctx=h[h.index<day].tail(504).copy()
            ctx.loc[ctx.index>=day-pd.Timedelta(hours=36),masked]=np.nan
            da,spread,center=s.predict_components(mod,query,ctx)
            out.append(pd.DataFrame(dict(da=da,signal=spread,center=center,clear=query[s.CLEAR],realised_spread=query[s.SETTLE]-query[s.CLEAR]),index=query.index))
        result=pd.concat(out).dropna(subset=['clear','realised_spread']).join(ref[['v3_buy','v3_sell']])
        result['center_error']=(result.center-(result.v3_buy+result.v3_sell)/2).abs()
        print(first,len(result),'max native center error',result.center_error.max(),flush=True)
        if result.center_error.isna().any() or result.center_error.max()>.000051:
            raise ValueError('Pinned heads do not match the recorded native center')
        result.to_parquet(root/('heads-'+first+'.parquet'))
