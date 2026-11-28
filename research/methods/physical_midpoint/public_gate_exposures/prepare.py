"""Join public noon-window cash to predeadline V5 feature receipts and official settled prices."""
import hashlib,json,sqlite3,sys
from pathlib import Path
import pandas as pd,numpy as np
HERE=Path(__file__).resolve().parent
SOURCE=Path('/private/tmp/sfh-thermal-gate/v5/forward')
STATE=Path.home()/'.local/state/sfhackathon/live/ledger.sqlite3'
BLOCK=['00_05','06_11','12_17','18_23']
EXTRA=['v5_spread','relative_da']
TEAM=['aLLMighty aLLMonds','gex','Els Quantre Fantàstics','2Good2BeTrue']

def load_gate(ds):
    p=SOURCE/f'forecast-{ds}.parquet';r=json.loads((SOURCE/f'{ds}.json').read_text());z=pd.read_parquet(p)
    if hashlib.sha256(p.read_bytes()).hexdigest()!=r['forecast_sha256'] or pd.Timestamp(r['server_after_book'])>=pd.Timestamp(r['deadline']) or pd.Timestamp(r['model']['end_exclusive'])>pd.Timestamp(r['gate']):
        raise ValueError('Unverified gate source for '+ds)
    assert len(z)==24 and z.index.equals(pd.date_range(ds,periods=24,freq='h',tz='UTC'))
    x=pd.DataFrame(index=z.index)
    for h,col in enumerate(BLOCK):x[col]=(x.index.hour//6==h).astype(float)
    x[EXTRA[0]]=(z.physical_spread/20).clip(-1,1);x[EXTRA[1]]=((z.da-z.da.median())/35).clip(-1,1)
    return x,r

def prepare(panel):
    f=pd.read_csv(panel,index_col='end');f.index=pd.to_datetime(f.index,utc=True)
    marks={}
    with sqlite3.connect(STATE.as_uri()+'?mode=ro',uri=True) as conn:
        for raw, in conn.execute("select data from results where substr(json_extract(data,'$.orders[0].delivery_utc'),1,10)>='2025-08-01'"):
            o=json.loads(raw)
            if o.get('voided_by'):continue
            for t in o['orders']:
                if t['pnl_available']:
                    marks[pd.Timestamp(t['delivery_utc'])]=t['realised_price_eur_mwh']-t['day_ahead_price_eur_mwh']
    source=[];gates=[];stamp={}
    for day in pd.date_range(f.index.min().normalize()-pd.Timedelta(days=2),f.index.max().normalize(),freq='D'):
        ds=str(day.date());xx,r=load_gate(ds);gates.append(xx);stamp[ds]=r['forecast_sha256'];source.append({k:r[k] for k in ['delivery_day','round_id','gate','server_after_book','deadline','forecast_sha256']})
    pd.DataFrame(source).to_csv(HERE/'sources.csv',index=False)
    hourly=pd.concat(gates);hourly['spread']=pd.Series(marks).reindex(hourly.index);hourly.to_parquet(HERE/'gate-hourly.parquet')
    for end,r in f.iterrows():
        cut=end-pd.Timedelta(days=int(r.n));h=hourly[(hourly.index>=cut)&(hourly.index<end)]
        assert len(h)==24*r.n and h.spread.notna().all() and abs(h.spread.mean()-r.spread)<.001
        features=h[BLOCK+EXTRA].mul(h.spread,axis=0).sum()/r.n
        assert np.max(np.abs(r[BLOCK]-features[BLOCK]))<.001
        f.loc[end,EXTRA]=features[EXTRA]
    f[TEAM+['n','spread']+BLOCK+EXTRA].to_csv(HERE/'windows.csv')

if __name__=='__main__':prepare(Path(sys.argv[1]))
