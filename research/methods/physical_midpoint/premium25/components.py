"""Recover the actual f0b3bba DA and spread on the released data vintage and audit the original center."""
from pathlib import Path
import json,sys
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
SUITE=Path('/private/tmp/sfh-thermal-source/research/methods/thermal_gate')
sys.path.insert(0,str(SUITE))
from candidate import ARCHIVE, HOUR, db
from frozen import DATA
from ledger import LiveMarketStore
from physical import v3
NATIVE=Path.home()/'.local/state/sfhackathon/research/auction-allocation-20261128/phase3-paper'
ROOT=Path('/private/tmp/sfh-thermal-gate/premium25')
ROOT.mkdir(exist_ok=True)
HIST=v3.indexed(pd.read_parquet(ARCHIVE/'prices_hourly')).dropna(subset=[v3.CLEAR,v3.SETTLE])
ARCH_REV=pd.read_parquet(ARCHIVE/'revisions_hourly_v3.parquet')
ARCH_COM=v3.load_commodities(ARCHIVE)

def dataset():
    """Load the same read-only live data and revision sources used by the pinned V3 writer."""
    with db() as c:
        st=LiveMarketStore.__new__(LiveMarketStore);st._db=c;st._base_revisions=ARCH_REV
        live=st._load_live_from_db();rev=st._load_revisions_from_db()
        cm=pd.read_sql('select commodity,delivery_date,price from live_commodities',c)
    cm.delivery_date=pd.to_datetime(cm.delivery_date,utc=True)
    comm=pd.concat([ARCH_COM,cm.pivot(index='delivery_date',columns='commodity',values='price')])
    return live,rev,comm[~comm.index.duplicated(keep='last')]

def recover(ds,data):
    """Fit on prior released V3 labels, use D−2 commodity vintage, and return both heads for all 24 hours."""
    live,rev,comm=data;day=pd.Timestamp(ds,tz='UTC');cut=day-36*HOUR
    previous=live[live.index<day].copy()
    previous.loc[previous.index>=cut,[v3.SETTLE,'demand_mw','wind_mw','solar_mw','thermal_available_mw']]=np.nan
    train=pd.concat([HIST,previous]);train=train[~train.index.duplicated(keep='last')].sort_index()
    mod=v3.fit_settlement(v3.attach_revisions(v3.attach_commodities(train,comm),rev))
    ctx=pd.concat([HIST.tail(504),previous.tail(504)]).sort_index();ctx=ctx[~ctx.index.duplicated(keep='last')]
    cyc=pd.date_range(day,periods=24,freq='h')
    ev=pd.read_parquet(DATA/'gate-inputs'/f'hourly-{ds}.parquet').loc[cyc].copy()
    quotes=pd.read_parquet(DATA/f'quotes-gate-{ds}.parquet')
    for k in ['trade_date','delivery_date']:quotes[k]=pd.to_datetime(quotes[k],utc=True)
    cost=quotes[(quotes.delivery_date==day)&(quotes.trade_date<=cut)].sort_values('trade_date').groupby('commodity').price.last()
    for k in v3.COMMODITIES:ev[k]=cost[k]
    da,sp,center=v3.predict_components(mod,ev,ctx)
    return pd.DataFrame(dict(native_da=da,native_spread=sp,center=center),index=cyc)

def checked(z,n):
    """Return the largest discrepancy between reconstructed and actual full native hourly centers."""
    b=pd.DataFrame(n);b.index=pd.to_datetime(b.delivery_utc,utc=True)
    center=(b[b.side=='buy'].groupby(level=0).price_eur_mwh.max()+b[b.side=='sell'].groupby(level=0).price_eur_mwh.min())/2
    assert len(z)==24 and center.index.equals(z.index)
    return (z.center-center).abs().max()

def archive():
    windows=[('2026-01-01','2026-01-12'),('2025-12-24','2025-12-31'),('2025-10-01','2025-10-08'),('2025-11-01','2025-11-08')]
    data=dataset();target=ROOT/'historical';target.mkdir(exist_ok=True)
    for first,last in windows:
        for t in pd.date_range(first,last):
            ds=str(t.date());out=target/f'{ds}.parquet'
            if out.exists():continue
            z=recover(ds,data);n=json.loads((NATIVE/f'ladders-{ds}.json').read_bytes())
            z['max_center_error']=checked(z,n['full_v3']);z.to_parquet(out)
            print(ds,round(z.max_center_error.iloc[0],6),flush=True)
if __name__=='__main__':
    with threadpool_limits(limits=1):archive()
