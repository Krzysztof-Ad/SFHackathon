"""Derive bounded 6 MW and 12 MW native bid changes using only the current gate's sources."""
import json,pickle,sqlite3,time
from pathlib import Path
import numpy as np,pandas as pd
from sfhackathon import connect
from sf_hackathon_client import APIError
from threadpoolctl import threadpool_limits
from model import HERE,DATA,STATE,digest,features,forecast_file,predict
NATIVE=Path.home()/'.local/state/sfhackathon/research/auction-allocation-20261128/phase3-paper'
DEST=DATA/'upside-tail-experiment'

def bookset(ds,z):
    """Modify at most two native bid limits per product and return original, control and reverse."""
    path=NATIVE/f'ladders-{ds}.json';n=json.loads(path.read_bytes());r=json.loads((DATA/'v5/forward'/f'{ds}.json').read_bytes());assert n['round_id']==r['round_id'] and pd.Timestamp(n['server_verified_at'])<pd.Timestamp(r['deadline'])
    b=pd.DataFrame(n['full_v3']);t=pd.to_datetime(b.delivery_utc,utc=True);assert len(b)==480 and b.volume_mw.eq(6.).all() and b.groupby(['delivery_utc','side']).size().eq(10).all()
    p=b.price_eur_mwh;buy=b.side.eq('buy');rank=p.where(buy).groupby(t).rank(ascending=False,method='first');ask=p.where(~buy).groupby(t).transform('min')
    floor=r['order_constraints']['price_floor_eur_mwh'];cap=r['order_constraints']['price_cap_eur_mwh'];basefair=z.da+z.physical
    choices={'native':b,'tail':b.copy(),'reverse':b.copy(),'nearest_morning':b.copy()}
    for name,eligible,widen,fair in [('tail',rank.le(2)&t.map(z.selected),10.,basefair+z.uplift.clip(upper=25)-5),('nearest_morning',rank.eq(1)&t.dt.hour.between(6,11)&t.map(z.physical.gt(0)),5.,basefair)]:
        move=np.minimum.reduce([np.full(len(b),widen),np.array(t.map(fair)-p),np.array(ask-.0001-p),np.array(cap-p)]).clip(0)
        shift=np.where(eligible,move,0).round(4)
        choices[name]['price_eur_mwh']=(p+shift).round(4)
        if name=='tail':choices['reverse']['price_eur_mwh']=(p-shift).clip(lower=floor).round(4)
    return choices,r,n

def released_labels(day):
    first=day-pd.Timedelta(days=33);end=day-pd.Timedelta(days=3)
    with sqlite3.connect(STATE.as_uri()+'?mode=ro',uri=True) as db:
        o=pd.read_sql('select delivery_utc,settlement from live_market where delivery_day>=? and delivery_day<? and voided_by is null and realised_available=1',db,params=[str(first.date()),str(end.date())])
    o.index=pd.to_datetime(o.delivery_utc,utc=True);values=[]
    for k,g in o.groupby(o.index.normalize()):
        if len(g)!=24:continue
        other=pd.read_parquet(forecast_file(str(k.date())),columns=['da','physical_spread'])
        values.append(g.settlement-(other.da+other.physical_spread))
    return pd.concat(values).sort_index() if values else pd.Series(dtype=float,index=pd.DatetimeIndex([],tz='UTC'))

def capture(ds,mod):
    if not ('2025-12-10'<=ds<='2025-12-21') or (DEST/f'{ds}.json').exists():return
    day=pd.Timestamp(ds,tz='UTC');labels=released_labels(day);z=predict(day,features(ds),mod,labels);books,r,n=bookset(ds,z);deadline=pd.Timestamp(r['deadline'])
    if pd.Timestamp.now(tz='UTC')>=deadline:raise ValueError(f'Late precommit {ds}')
    with connect(timeout=2.5,max_retries=0) as client:
        u=client.get_game_status();assert str(u['current_round']['id'])==r['round_id'] and u['current_round']['state']=='open'
        DEST.mkdir(exist_ok=True);p=DEST/f'{ds}.orders.json';p.write_text(json.dumps({k:v.to_dict('records') for k,v in books.items()},separators=(',',':'),allow_nan=False));pred=DEST/f'{ds}.pred.parquet';z.to_parquet(pred);lag=DEST/f'{ds}.lags.parquet';labels.to_frame('residual').to_parquet(lag)
        vv=client.get_game_status();assert str(vv['current_round']['id'])==r['round_id'] and vv['current_round']['state']=='open' and pd.Timestamp(vv['server_time'])<deadline
        rec=dict(day=ds,round_id=r['round_id'],design_sha256=digest(HERE/'design.json'),fit_sha256=digest(HERE/'model.pkl'),source_sha256=r['forecast_sha256'],native_sha256=digest(NATIVE/f'ladders-{ds}.json'),orders_sha256=digest(p),probabilities_sha256=digest(pred),earlier_outcomes_sha256=digest(lag),before=u['server_time'],after=vv['server_time'],deadline=deadline,selected=int(z.selected.sum()))
        (DEST/f'{ds}.json').write_text(json.dumps(rec,default=str,indent=2));print(ds,'selected',rec['selected'],flush=True)
if __name__=='__main__':
    mod=pickle.loads((HERE/'model.pkl').read_bytes())
    with threadpool_limits(limits=1):
        while not (DEST/'2025-12-21.json').exists():
            ds=max((DATA/'v5/forward').glob('20??-??-??.json')).stem
            try:capture(ds,mod)
            except (FileNotFoundError,json.JSONDecodeError):pass
            except APIError as e:
                if e.status_code not in (None,409,429,502,503,504):raise
            time.sleep(.5)
