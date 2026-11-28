"""Apply the fixed five-day relative cash rule using only old, completely scored delivery days."""
from pathlib import Path
import json
import pandas as pd
import numpy as np

HERE = Path(__file__).resolve().parent
DATA = Path('/private/tmp/sfh-thermal-gate/v5/scored-forward.parquet')
V3 = 'v3_native'
CAPPED = 'v5_no_trail_native_cap5'
FULL_V5 = 'v5_no_trail_native'


def samples(path=DATA):
    """Return complete 60 MW hourly observations for all three fixed original books."""
    z = pd.read_parquet(path)
    z = z[z.cap.eq(60) & z.model.isin([V3, CAPPED, FULL_V5])].copy()
    z['day'] = z.time.dt.normalize()
    counts = z.groupby(['day', 'model']).time.nunique().unstack()
    days = counts[counts.eq(24).all(axis=1)].index
    return z[z.day.isin(days)]


def choice(day, cash):
    """Determine the whole-day book, prior five cash differences and completeness flag."""
    dates = pd.date_range(day - pd.Timedelta(days=8), periods=5, freq='D')
    earlier = cash.reindex(dates)
    differences = (earlier[FULL_V5] - earlier[V3])
    return bool(differences.notna().all() and differences.sum()>0), differences, bool(differences.notna().all())


def evaluate():
    data = samples()
    daily = data.groupby(['day','model']).pnl.sum().unstack()
    volume = data.groupby(['day','model']).mwh.sum().unstack()
    base = data[data.model.eq(V3)]
    spread = (base.settlement - base.clearing).groupby(base.day).mean()
    rows = []
    for day in daily.index:
        use, it, have = choice(day, daily)
        row = dict(day=day,capped=use,complete=have,prior_lift=it.sum() if have else np.nan,spread=spread[day])
        for name,model in [('native',V3),('fixed_cap',CAPPED),('uncapped',FULL_V5),('adaptive',CAPPED if use else V3),('inverted',V3 if use else CAPPED)]:
            row[name]=daily.loc[day,model];row[name+'_mwh']=volume.loc[day,model]
        rows.append(row)
    return pd.DataFrame(rows).set_index('day')


def report(z):
    """Measure paired evidence on full windows and on realized down/flat/up markets."""
    for ref in ['native','fixed_cap','inverted']:
        d=z.adaptive-z[ref]
        eq=np.r_[0,z.adaptive.cumsum()]
        print(ref,'n',len(z),'cap chosen',z.capped.sum(),'cash',round(z.adaptive.sum()),'lift',round(d.sum()),'W/T/L',[(d>.01).sum(),(d.abs()<=.01).sum(),(d<-.01).sum()],'ex best2',round(d.sum()-d.nlargest(2).sum()),'drawdown',round((np.maximum.accumulate(eq)-eq).max()))
    groups=pd.cut(z.spread,[-np.inf,-10,10,np.inf],labels=['down','flat','up'])
    print(z.assign(ref=z.adaptive-z.native,cap=z.adaptive-z.fixed_cap).groupby(groups,observed=True)[['ref','cap']].agg(['sum','size']).round().to_string())


if __name__=='__main__':
    z=evaluate();z=z[z.complete];end=pd.Timestamp('2025-10-07',tz='UTC')
    for name,x in [('early',z[z.index<'2025-09-01']),('September October',z[(z.index>='2025-09-01')&(z.index<=end)]),('all',z[z.index<=end])]:
        print(name);report(x)
    z[z.index<=end].to_csv(HERE/'discovery-daily.csv')
