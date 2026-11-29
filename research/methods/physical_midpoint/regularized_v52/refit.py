"""Rebuild the four published regularized physical heads using original embargoed V5 training snapshots."""
import argparse
import json
import os
from pathlib import Path
import pickle
import sys

import numpy as np
import pandas as pd
from sklearn.base import clone
from threadpoolctl import threadpool_limits

T = Path(os.environ.get('SFH_THERMAL_METHODS','/private/tmp/sfh-thermal-source/research/methods/thermal_gate'))
sys.path.insert(0,str(T))
os.environ.setdefault('SFH_THERMAL_DATA','/private/tmp/sfh-thermal-gate')
from v52 import extra, ROUTES, OUT as LEGACY
from v5 import digest, load, inputs, block, OUT as V5, orders
from physical import error
from frozen import DATA

DEST = DATA/'regularized-v52-independent'
W = {'wind': .8, 'load': .8, 'solar': .5, 'th': .5}
ROUTE = {'wind': 'wind','th':'thermal'}
TUNE = dict(learning_rate=.03, max_leaf_nodes=12, min_samples_leaf=100, l2_regularization=30)


def columns(x, extra_frame, target):
    """Route the V5.2 wind and thermal features to their original heads."""
    return x.join(extra_frame[ROUTES[ROUTE[target]]]) if target in ROUTE else x


def fit(period):
    """Keep existing fitted Ridge and regularize its matching HGB tree, with original gate cutoff."""
    folder=DEST/str(period.date())
    folder.mkdir(exist_ok=True, parents=True)
    p=folder/'heads.pkl'
    if p.exists() and (folder/'receipt.json').exists():
        return
    baseline, proof = load(period)
    train=V5/'fits'/str(period.date())/'training-gates.parquet'
    assert digest(train)==proof['training_sha256']
    h=pd.read_parquet(train)
    cutoff=pd.Timestamp(proof['end_exclusive'])
    assert cutoff <= period-pd.Timedelta(hours=36)
    x=inputs(h,h).loc[:,list(baseline[3])]
    yr=error(h)
    extras=extra(h,h)
    old_file=LEGACY/'fits'/str(period.date())/'heads.pkl'
    old={}
    if old_file.exists():
        marker=json.loads(old_file.with_name('receipt.json').read_bytes())
        assert digest(old_file)==marker['heads_sha256'] and marker['original_model']==proof['model_sha256']
        old=pickle.loads(old_file.read_bytes())
    heads={}
    lasts={}
    for target in W:
        xx=columns(x,extras,target)
        mask=(x.index<cutoff)&yr[target].notna()
        lasts[target] = [mask.sum().item(),str(x.index[mask].max())]
        if target in old:
            ridge, tree=old[target]
        elif target in ROUTE:
            ridge, tree=(clone(a).fit(xx[mask],yr.loc[mask,target]) for a in baseline[1][target])
        else:
            ridge, tree=baseline[1][target]
        regular=clone(tree).set_params(**TUNE).fit(xx[mask],yr.loc[mask,target])
        heads[target]=(ridge,tree,regular)
    p.write_bytes(pickle.dumps(heads))
    receipt=dict(block=str(period.date()),cutoff=str(cutoff),target_rows_last=lasts,source_v5=proof,
                 original_v52_heads=digest(old_file) if old_file.exists() else 'reconstructed from original training',
                 regularized_sha=digest(p),source_code=digest(Path(__file__)),params=TUNE,weights=W)
    (folder/'receipt.json').write_text(json.dumps(receipt,indent=2))
    print('trained',period.date(),flush=True)


def predict(day, base, heads):
    """Validate original predictions on the available predeadline V5.2 receipt, then replace only head blends."""
    path=DATA/'gate-inputs'/f'hourly-{day.date()}.parquet'
    h=pd.read_parquet(path)
    ev=h.loc[h.index.normalize()==day]
    ctx=h.loc[h.index<day]
    for k in ['realised_price_eur_mwh','wind_mw','solar_mw','demand_mw','thermal_available_mw']:
        if k in h:
            assert ev[k].isna().all() and ctx.loc[ctx.index>=day-pd.Timedelta(hours=12),k].isna().all()
    j=json.loads((V5/'forward'/f'{day.date()}.json').read_bytes())
    orig=V5/'forward'/f'forecast-{day.date()}.parquet'
    assert pd.Timestamp(j['server_after_book'])<pd.Timestamp(j['deadline']) and digest(orig)==j['forecast_sha256']
    y=pd.read_parquet(orig)
    xs=inputs(ev,ctx).loc[:,list(base[3])]
    extras=extra(ev,h)
    old, new={},{}
    for target, weight in W.items():
        bx=columns(xs, extras, target)
        ridge, tree, regular=heads[target]
        ref=sum(m.predict(xs) for m in base[1][target])/2
        np.testing.assert_allclose(ref, y[target], atol=1e-7,rtol=0)
        r=ridge.predict(bx)
        old[target]=(r+tree.predict(bx))/2
        new[target]=weight*r+(1-weight)*regular.predict(bx)
    for label, pred in [('p0',old),('p1',new)]:
        y[label]=base[2].predict(pd.DataFrame(pred,index=ev.index)[['load','wind','solar','th']])
    legacy=LEGACY/'forward'/f'forecast-{day.date()}.parquet'
    check=legacy.with_name(str(day.date())+'.json')
    y['legacy_verified']=False
    if legacy.exists() and check.exists():
        r=json.loads(check.read_bytes())
        if r.get('status')=='captured':
            assert digest(legacy)==r['forecast_sha256'] and pd.Timestamp(r['server_after_book'])<pd.Timestamp(r['deadline'])
            np.testing.assert_allclose(y.p0,pd.read_parquet(legacy).v52,atol=1e-7,rtol=0)
            y['legacy_verified']=True
    y['inputs_sha']=digest(path)
    return y


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('blocks',nargs='+')
    a=ap.parse_args()
    with threadpool_limits(limits=1):
        for date in a.blocks:
            fit(pd.Timestamp(date,tz='UTC'))
