"""Check inferred hourly positions against our team's observable official fills in held-out windows."""
import json,sqlite3
import numpy as np,pandas as pd
from prepare import HERE,STATE,BLOCK,EXTRA
c=pd.read_csv(HERE/'coefficients.csv')
h=pd.read_parquet(HERE/'gate-hourly.parquet');f=pd.read_csv(HERE/'windows.csv',index_col='end');f.index=pd.to_datetime(f.index,utc=True)
dates=f[f.index>='2025-10-01'];period=pd.DatetimeIndex(sorted({t for end,row in dates.iterrows() for t in pd.date_range(end-pd.Timedelta(days=row.n),end-pd.Timedelta(hours=1),freq='h')}))
pos={}
with sqlite3.connect(STATE.as_uri()+'?mode=ro',uri=True) as db:
    for raw, in db.execute("select data from results where substr(json_extract(data,'$.orders[0].delivery_utc'),1,10)>='2025-09-29'"):
        j=json.loads(raw)
        if j.get('voided_by'):continue
        for v in j['orders']:
            if v['pnl_available']:
                t=pd.Timestamp(v['delivery_utc']);pos[t]=pos.get(t,0.)+v['filled_mw']*(1 if v['side']=='buy' else -1)
y=pd.Series(pos).reindex(period);assert y.notna().all()
out=[];hourly=pd.DataFrame(dict(official=y))
for m in ['blocks','features']:
    cc=c[c.team.eq('2Good2BeTrue')&c.model.eq(m)].iloc[0];cols=BLOCK+(EXTRA if m=='features' else [])
    q=h.loc[period,cols]@cc[cols].astype(float);hourly[m]=q;active=y.abs().gt(.001)
    out.append(dict(model=m,hours=len(y),actual_mean=y.mean(),pred_mean=q.mean(),mw_mae=(y-q).abs().mean(),corr=q.corr(y),n_nonzero=active.sum(),fill_direction_accuracy=(np.sign(q[active])==np.sign(y[active])).mean()))
pd.DataFrame(out).to_csv(HERE/'own-position-check.csv',index=False);hourly.to_parquet(HERE/'own-position-hourly.parquet');print(pd.DataFrame(out).round(3).to_string(index=False))
