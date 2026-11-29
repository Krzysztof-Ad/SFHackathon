"""Apply switch decisions and re-clear each soft-interpolated price ladder before scoring."""
import argparse,json,time
from pathlib import Path
import numpy as np,pandas as pd
from run import CAPS,HERE,OUT,engine
CBASE={c:engine.parameters.index((c,4.5,30.5,1.35,'equal')) for c in CAPS}
CTIGHT={c:engine.parameters.index((c,4.5,14.,1.35,'equal')) for c in CAPS}
CSOFT={c:engine.parameters.index((c,4.5,22.,1.35,'equal')) for c in CAPS}
def apply(z):
    """Replace only the unused 22-span slots with the desired probability interpolation."""
    for _,r in z.iterrows():
        cap=int(r.cap);engine.move[CSOFT[cap]]=float(r.p)*engine.move[CTIGHT[cap]]
def result(day,arr,g):
    rows=[]
    for _,route in g.iterrows():
        cap=int(route.cap);n=arr[CBASE[cap]];t=arr[CTIGHT[cap]]
        for name,k in [('native',CBASE[cap]),('tight',CTIGHT[cap]),('hard',CTIGHT[cap] if route.hard else CBASE[cap]),('soft',CSOFT[cap])]:
            v=arr[k];r=dict(day=day,cap=cap,portfolio=name,p=route.p,hard=route.hard,usable=route.usable,tight_wins=t[2]>n[2])
            r.update(dict(zip(engine.FIELDS,v)));r['lift_native']=v[2]-n[2];r['lift_tight']=v[2]-t[2];r['stress5_native']=r['lift_native']-5*v[5]
            rows.append(r)
    return rows
def grade(forward):
    if forward:
        fs=sorted((OUT/'forward').glob('20??-??-??.json'));rows=[]
        for f in fs:
            j=json.loads(f.read_bytes());assert pd.Timestamp(j['server_time'])<pd.Timestamp(j['deadline']);rows.extend(dict(day=j['day'],**d) for d in j['routes'])
        if not rows:return
        z=pd.DataFrame(rows)
    else:z=pd.read_csv(OUT/'historical-routes.csv')
    lookup={str(d):b for d,b in z.groupby('day')};h=[];labels=pd.read_parquet(engine.FROZEN);labels.index=pd.to_datetime(labels.delivery_utc,utc=True);labels=labels.dropna(subset=['clearing','spread','v3_buy','v3_sell'])
    if not forward:
        for m in pd.period_range('2024-07','2024-12',freq='M'):
            all_days=engine.archive(str(m),labels,lambda day:apply(lookup[day]) if day in lookup else None)
            for d,a in all_days.items():
                if d in lookup and a[0,0]==24:h.extend(result(d,a,lookup[d]))
    for d,r in lookup.items():
        if d<'2025-08-01':continue
        apply(r);a=engine.live(d)
        if a is not None:h.extend(result(d,a,r))
    if not h:return
    q=pd.DataFrame(h);where=OUT/('forward-results' if forward else 'historical-results');where.mkdir(exist_ok=True)
    q.to_parquet(where/'daily.parquet',index=False);windows={'all':q}
    if forward:windows.update(first6=q[q.day<='2026-02-20'],last6=q[q.day>'2026-02-20'])
    else:windows.update(archive=q[q.day<'2025'],archiveQ3=q[q.day<'2024-10-01'],archiveQ4=q[q.day.between('2024-10-01','2024-12-31')],live=q[q.day>='2025'],aug_sep=q[q.day.between('2025-08-01','2025-09-30')],oct_nov=q[q.day.between('2025-10-01','2025-11-30')],dec_jan=q[q.day>='2025-12-01'])
    reports=[]
    for label,block in windows.items():
        for (cap,policy),v in block.groupby(['cap','portfolio']):
            v=v.sort_values('day');eu=np.r_[0,v.fb1.cumsum()];won=v.tight_wins.astype(bool);hard=v.hard.astype(bool);sw=(won!=won.shift(1))&pd.to_datetime(v.day).diff().eq(pd.Timedelta(days=1))
            reports.append(dict(period=label,cap=cap,policy=policy,days=len(v),eligible=v.usable.sum(),tight_choices=hard.sum(),mean_p=v.p.mean(),wins=(v.lift_native>.01).sum(),hard_accuracy=(hard==won).mean(),transition_outcomes=sw.sum(),transition_accuracy=(hard[sw]==won[sw]).mean(),up_capture=v.loc[won,'lift_native'].sum(),down_cost=v.loc[~won,'lift_native'].sum(),drawdown=(np.maximum.accumulate(eu)-eu).max(),worst=v.fb1.min(),**v[['cash','fb1','fb2','lift_native','lift_tight','changed_mwh','stress5_native']].sum().to_dict()))
    pd.DataFrame(reports).to_csv(where/'summary.csv',index=False);print(where,len(q.day.unique()),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--forward',action='store_true');args=a.parse_args();grade(args.forward)
