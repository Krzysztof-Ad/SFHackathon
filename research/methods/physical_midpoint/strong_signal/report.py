"""Report fixed, nonlinear and sizing controls with signed edge, penetration, and calendar-day uncertainty."""
from pathlib import Path
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
DEST=Path('/private/tmp/sfh-thermal-gate/strong-signal')
tables=[];cal=[];days=[]
for market in ['archive','rival']:
    h=pd.read_parquet(DEST/f'{market}.parquet')
    h['day']=h.t.dt.normalize()
    base=h[h.policy.eq('native')].set_index(['t','cap'])
    key=pd.MultiIndex.from_frame(h[['t','cap']])
    for col in ['c0','fb1','fb2']:
        h['delta_'+col]=h[col]-base[col].reindex(key).to_numpy()
    h['stress5']=h.delta_fb1-5*h.changed
    h['stress15']=h.delta_fb1-15*h.changed
    h['gross5']=h.delta_fb1-5*(h.net.abs()-base.net.abs().reindex(key).to_numpy())
    h['directional_fill']=np.sign(h.signal)*h.net/h.cap
    h['fill80']=h.directional_fill>=.799999
    h['full']=h.directional_fill>=.999999
    h['adverse']=np.sign(h.signal)*h.spread<0
    h['adverse_delta']=h.delta_fb1*h.adverse
    h['favorable_delta']=h.delta_fb1*~h.adverse
    hourly=h[(h.cap==60)&h.policy.eq('native')][['day','t','signal','spread']].copy()
    for tau in [12,15]:
        for tag,sub in [('all',hourly),('first',hourly[hourly.day<('2024-07-01' if market=='archive' else '2025-12-01')]),('last',hourly[hourly.day>=('2024-07-01' if market=='archive' else '2025-12-01')])]:
            for group,b in [('weak',sub[sub.signal.abs()<=tau]),('strong',sub[sub.signal.abs()>tau]),('long',sub[sub.signal>tau]),('short',sub[sub.signal< -tau])]:
                if b.empty:continue
                e=np.sign(b.signal)*b.spread
                y=pd.DataFrame(dict(day=b.day,edge=e,hit=e>0)).groupby('day').agg(edge=('edge','sum'),hit=('hit','sum'),n=('hit','size'))
                rr=np.random.default_rng(136).integers(0,len(y),size=(2000,len(y)))
                emp=y.to_numpy()[rr].sum(axis=1);ci=np.quantile(emp[:,:2]/emp[:,2,None],[.025,.975],axis=0)
                cal.append(dict(market=market,period=tag,tau=tau,group=group,hours=len(b),days=len(y),mean=e.mean(),std=e.std(),
                                hit=(e>0).mean(),p10=e.quantile(.1),p90=e.quantile(.9),low_mean=ci[0,0],hi_mean=ci[1,0],low_hit=ci[0,1],hi_hit=ci[1,1]))
    conditions={'all':np.ones(len(h),bool),'first':h.day<('2024-07-01' if market=='archive' else '2025-12-01'),
                'last':h.day>=('2024-07-01' if market=='archive' else '2025-12-01'),
                'strong15':h.signal.abs()>15,'long15':h.signal>15,'short15':h.signal< -15,
                'weak15':h.signal.abs()<=15,'strong12':h.signal.abs()>12}
    for part,mask in conditions.items():
        for (cap,policy),x in h[mask].groupby(['cap','policy'],observed=True):
            totals=x.groupby('day').agg(lift=('delta_fb1','sum'),s5=('stress5','sum'),cash=('fb1','sum'))
            tables.append(dict(market=market,part=part,cap=cap,policy=policy,hours=len(x),days=len(totals),
                    q_mean=x.directional_fill.mean(),q80=x.fill80.mean(),full=x.full.mean(),cash=x.fb1.sum(),
                    d0=x.delta_c0.sum(),d1=x.delta_fb1.sum(),d2=x.delta_fb2.sum(),s5=x.stress5.sum(),s15=x.stress15.sum(),
                    ex2=totals.lift.sum()-totals.lift.nlargest(2).sum(),s5_ex2=totals.s5.sum()-totals.s5.nlargest(2).sum(),
                    gross5=x.gross5.sum(),best=totals.lift.max(),worst=totals.lift.min(),worst_cash=totals.cash.min(),
                    adverse=x.adverse_delta.sum(),favorable=x.favorable_delta.sum(),changed=x.changed.sum(),queue=x.queue.sum()))
            if part=='all':
                totals=totals.reset_index().assign(market=market,cap=cap,policy=policy);days.append(totals)
pd.DataFrame(tables).to_csv(DEST/'policies.csv',index=False)
pd.DataFrame(cal).to_csv(DEST/'signals.csv',index=False)
pd.concat(days).to_parquet(DEST/'daily.parquet',index=False)
