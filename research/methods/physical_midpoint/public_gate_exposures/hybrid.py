"""Create market-boundary-safe translations of the original 480-rung V3 book."""
from pathlib import Path
import json,hashlib,time
import numpy as np,pandas as pd
from sfhackathon import connect
from portfolio import FORECAST,HERE,TEAM,forecasts
NATIVE=Path.home()/'.local/state/sfhackathon/research/auction-allocation-20261128/phase3-paper'
DEST=FORECAST/'hybrid'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def books(ds,archived):
    q,r=forecasts(ds,archived);native=NATIVE/f'ladders-{ds}.json';v=json.loads(native.read_bytes());assert v['round_id']==r['round_id'] and pd.Timestamp(v['server_verified_at'])<pd.Timestamp(r['deadline'])
    base=pd.DataFrame(v['full_v3']);grid=pd.to_datetime(base.delivery_utc,utc=True);lim=r['order_constraints'];diff=q.top_three_median-q[TEAM[-1]]
    rate=pd.Series(np.where(diff>12,2.5,np.where(diff< -12,-2.5,0)),index=diff.index)
    assert len(base)==480 and base.volume_mw.eq(6.).all() and base.groupby(['delivery_utc','side']).size().eq(10).all()
    result={'hybrid_native':v['full_v3']}
    for name,sign in [('hybrid',1),('hybrid_reverse',-1)]:
        price=base.price_eur_mwh;shift=(grid.map(rate)*sign).clip(lower=lim['price_floor_eur_mwh']-price.groupby(grid).transform('min'),upper=lim['price_cap_eur_mwh']-price.groupby(grid).transform('max'))
        b=base.copy();b.price_eur_mwh=(price+shift).round(4);result[name]=b.to_dict('records')
    return result,r,digest(native),rate

def capture(ds):
    destination=DEST/f'{ds}.json'
    if destination.exists():return
    out,r,n,rate=books(ds,True);deadline=pd.Timestamp(r['deadline'])
    if pd.Timestamp.now(tz='UTC')>=deadline:return
    with connect(timeout=2,max_retries=0) as c:
        u=c.get_game_status()
        if str(u['current_round']['id'])!=r['round_id'] or u['current_round']['state']!='open':return
        DEST.mkdir(exist_ok=True)
        path=DEST/f'{ds}.orders.json';path.write_text(json.dumps(out,separators=(',',':'),allow_nan=False))
        v=c.get_game_status()
        if str(v['current_round']['id'])!=r['round_id'] or v['current_round']['state']!='open' or pd.Timestamp(v['server_time'])>=deadline:return
        destination.write_text(json.dumps(dict(day=ds,round_id=r['round_id'],before=str(u['server_time']),after=str(v['server_time']),deadline=str(deadline),orders_sha256=digest(path),native_sha256=n,design_sha256=digest(HERE/'hybrid-design.json'),exposure_receipt_sha256=digest(FORECAST/f'{ds}.json'),up=int((rate>0).sum()),down=int((rate<0).sum())),indent=2));print(ds,'up/down',(rate>0).sum(),(rate<0).sum(),flush=True)
if __name__=='__main__':
    from sf_hackathon_client import APIError
    while True:
        f=max(FORECAST.glob('20??-??-??.json'),default=None)
        if f is not None:
            try:capture(f.stem)
            except (FileNotFoundError,json.JSONDecodeError):pass
            except APIError as e:
                if e.status_code not in (None,409,429,502,503,504):raise
        time.sleep(.4)
