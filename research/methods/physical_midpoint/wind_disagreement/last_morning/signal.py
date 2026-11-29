"""Test whether an already settled previous-morning V5 error persists into the next UTC morning."""
import sys,json,hashlib
from pathlib import Path
import numpy as np,pandas as pd
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import study

def capture(ds, use_residual):
    info,b,r=study.gate(ds);day=pd.Timestamp(ds,tz='UTC');y=day-pd.Timedelta(days=1);label=str(y.date())
    idx=pd.date_range(y+pd.Timedelta(hours=6),periods=6,freq='h')
    path=study.DATA/'v5/forward'/f'forecast-{label}.parquet'
    p=json.loads((path.parent/f'{label}.json').read_bytes());assert hashlib.sha256(path.read_bytes()).hexdigest()==p['forecast_sha256'] and pd.Timestamp(p['server_after_book'])<pd.Timestamp(p['deadline'])
    previous=pd.read_parquet(path,columns=['physical_spread']).reindex(idx).physical_spread
    original=pd.read_parquet(study.DATA/'gate-inputs'/f'hourly-{ds}.parquet',columns=['realised_price_eur_mwh','day_ahead_price_eur_mwh']).reindex(idx)
    e=original.realised_price_eur_mwh-original.day_ahead_price_eur_mwh-previous
    m=e.mean() if e.notna().all() else np.nan
    info['early_residual']=m
    info['gate']=(info.index.hour>=6)&(info.index.hour<=11)&info.sp.gt(0)&(bool(m>25) if use_residual else True)
    return info,b,r

if __name__=='__main__':
    sys.path.insert(0,str(Path(sys.argv[1])/'research/methods'));import score_wider_phase as a
    for key,cond in [('residual',True),('every_positive_morning',False)]:
        study.study(a,lambda ds:capture(ds,cond),HERE/key)
