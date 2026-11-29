"""Seal exact fallback, spread-only, opposite-spread and whole-price books during each registered open round."""
import json,hashlib,time
from datetime import datetime,timezone
from pathlib import Path
import numpy as np,pandas as pd
from sfhackathon import connect
from components import DATA,ROOT,NATIVE,checked,dataset,recover,threadpool_limits
HERE=Path(__file__).resolve().parent;SRC=DATA/'v5/forward';OUT=ROOT/'forward';REG=HERE/'registration.json'
FIRST='2026-01-20';LAST='2026-01-31'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def build(ds,z):
    """Use the documented native head only after exact center verification and return all four complete books."""
    nf=NATIVE/f'ladders-{ds}.json';rf=SRC/f'{ds}.json';pred=SRC/f'forecast-{ds}.parquet';levels=SRC/f'orders-no-trail-{ds}.parquet'
    n=json.loads(nf.read_bytes());r=json.loads(rf.read_bytes());assert n['round_id']==r['round_id'] and sha(pred)==r['forecast_sha256'] and sha(levels)==r['no_trail_sha256']
    native=pd.DataFrame(n['full_v3']);physical=pd.read_parquet(pred).physical_spread;w=pd.read_parquet(levels)
    error=None if z is None else float(checked(z,n['full_v3']));using=error is not None and error<=.000051
    delta=.25*(physical-z.native_spread) if using else physical*0
    caps=r['order_constraints'];floor=caps['price_floor_eur_mwh'];ceiling=caps['price_cap_eur_mwh']
    allbooks={k:native.copy() for k in ['native','premium','reverse','whole_price']}
    for ts,group in native.groupby('delivery_utc'):
        t=pd.Timestamp(ts);assert group.volume_mw.eq(6).all() and len(group)==20
        d=delta.loc[t];lo=floor-group.price_eur_mwh.min();hi=ceiling-group.price_eur_mwh.max()
        for name,move in [('premium',d),('reverse',-d)]:
            allbooks[name].loc[group.index,'price_eur_mwh']=(group.price_eur_mwh+np.clip(move,lo,hi)).round(4)
        grid=w.loc[t];ix=np.searchsorted(grid.mw.to_numpy().cumsum(),np.arange(3,60,6))
        for side in ['buy','sell']:
            native_side=group[group.side.eq(side)].sort_values('price_eur_mwh',ascending=side=='sell');assert len(native_side)==10
            allbooks['whole_price'].loc[native_side.index,'price_eur_mwh']=np.round(.75*native_side.price_eur_mwh.to_numpy()+.25*grid[side].to_numpy()[ix],4)
    return {k:b.to_dict('records') for k,b in allbooks.items()},r,dict(using=using,max_center_error=error,native_sha=sha(nf),v5_forecast_sha=sha(pred),v5_rungs_sha=sha(levels))
def run():
    OUT.mkdir(exist_ok=True)
    with connect(timeout=3,max_retries=0) as client:
        memo={}
        while not (OUT/f'{LAST}.json').exists():
            first=max((DATA/'gate-inputs').glob('hourly-20??-??-??.parquet')).stem[-10:]
            if FIRST<=first<=LAST and first not in memo:
                try:
                    memo[first]=recover(first,dataset());print('heads',first,flush=True)
                except Exception as e:print('heads',first,type(e).__name__,str(e)[:100],flush=True)
            ds=max(SRC.glob('20??-??-??.json')).stem
            if FIRST<=ds<=LAST and not (OUT/f'{ds}.json').exists():
                try:
                    z=memo.get(ds);b,r,provenance=build(ds,z);deadline=pd.Timestamp(r['deadline'])
                    if pd.Timestamp.now(tz='UTC')<deadline-pd.Timedelta(seconds=.5):
                        a=client.get_game_status();assert str(a['current_round']['id'])==r['round_id'] and a['current_round']['state']=='open'
                        f=OUT/f'{ds}.orders.json';f.write_text(json.dumps(b,separators=(',',':'),allow_nan=False))
                        if z is not None:
                            pred=OUT/f'{ds}.components.parquet';z.to_parquet(pred);provenance['native_heads_sha']=sha(pred)
                        q=client.get_game_status();assert str(q['current_round']['id'])==r['round_id'] and q['current_round']['state']=='open' and pd.Timestamp(q['server_time'])<deadline
                        proof=dict(day=ds,round_id=r['round_id'],before=a['server_time'],after=q['server_time'],deadline=r['deadline'],orders_sha=sha(f),registration_sha=sha(REG),**provenance)
                        (OUT/f'{ds}.json').write_text(json.dumps(proof,indent=2,default=str));print(ds,provenance,flush=True)
                except Exception as e:print('books',ds,type(e).__name__,str(e)[:100],flush=True)
            time.sleep(.4)
if __name__=='__main__':
    with threadpool_limits(limits=1):run()
