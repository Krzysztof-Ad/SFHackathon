"""Isolate which original buy rung is displaced, holding each gate and new target price identical."""
import json,sqlite3,sys
from pathlib import Path
import pandas as pd,numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from study import DATA,NATIVE,STATE
def run(auc):
    z=pd.read_parquet(HERE/'every_positive_morning/hourly.parquet');z=z[z.active]
    rows=[]
    with sqlite3.connect(STATE.as_uri()+'?mode=ro',uri=True) as db:
        for ds,f in z.groupby('day'):
            day=pd.Timestamp(ds,tz='UTC');src=json.loads((NATIVE/f'ladders-{ds}.json').read_bytes());native=auc.order_frame(src['full_v3'])
            r=db.execute('select data from results where complete=1 and round_id=?',(src['round_id'],)).fetchone();o=auc.order_frame(json.loads(r[0])['orders'])
            curve=DATA/f'curves-{ds}-{(day+pd.Timedelta(days=1)).date()}.parquet'
            cg=pd.read_parquet(curve).groupby('delivery_utc')
            for row in f.itertuples():
                t=row.utc;h=o[o.delivery_utc.eq(t)];g=native[native.delivery_utc.eq(t)];b,s,bv,sv=auc.arrays(g)
                fills=h.groupby('side').filled_mw.sum();actual_px=h.day_ahead_price_eur_mwh.iloc[0];st=h.realised_price_eur_mwh.iloc[0]
                m=auc.normalize_prices(*cg.get_group(t)[auc.CURVES].to_numpy().T);rem,_=auc.validate_reinsertion(m,auc.arrays(h),actual_px,(fills.buy,fills.sell))
                desired=round(b.max()+row.step,4);assert b.max()<desired<s.min()
                pos={}
                for name,i in [('nearest',b.argmax()),('outer_same_target',b.argmin())]:
                    eb=b.copy();eb[i]=desired;px,(bl,bu),(sl,su)=auc.fill_bounds(rem,(eb,s,bv,sv));net=bl-sl;cash=net*(st-px);assert len(np.unique(eb))==len(eb)
                    pos[name]=net
                    rows.append(dict(day=ds,utc=t,mode=name,target=desired,clearing=px,target_on_clearing=abs(desired-px)<.000051,old=round(b[i],4),incremental_mwh=net-row.native_net,incremental_cash=cash-row.native,queue_range=abs((bu-bl+su-sl)*(st-px)),cross=desired>=s.min(),same_price_buy=0))
                    if name=='nearest':assert abs(cash-row.up)<.2
                assert -.003<=pos['outer_same_target']-pos['nearest']<=6.003
    q=pd.DataFrame(rows);q.to_parquet(HERE/'rung-dispatch.parquet',index=False)
    for n,v in [('all',q),('prior_outer_trial',q[q.day.between('2025-10-23','2025-11-03')])]:
        print(n,v.groupby('mode').agg(hours=('utc','size'),changed_fills=('incremental_mwh',lambda x:(x.abs()>.001).sum()),delta_mwh=('incremental_mwh','sum'),delta_cash=('incremental_cash','sum'),target_on_clearing=('target_on_clearing','sum'),marginal_queue_width=('queue_range','sum')).round(2).to_string())
if __name__=='__main__':
    sys.path.insert(0,str(Path(sys.argv[1])/'research/methods'));import score_wider_phase as auc
    run(auc)
