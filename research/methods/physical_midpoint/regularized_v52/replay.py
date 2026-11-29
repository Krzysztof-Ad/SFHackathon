"""Compare full regularized and legacy V5.2 against native at actual 60 MW rival curves."""
import argparse
import json
from pathlib import Path
import pickle
import sqlite3
import sys

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from refit import DEST, DATA, V5, block, digest, fit, load, orders, predict
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'selective_short'))
from books import original, sha, DB
from grade import a, keys, curve


def day_rows(day, estimators):
    """Remove accepted orders, validate clearing and fills, and reinsert each quote schedule."""
    day_text=str(day.date())
    cfile=curve(day_text,False)
    src=V5/'forward'/f'{day_text}.json'
    if not cfile or not src.exists():
        return
    r=json.loads(src.read_bytes())
    rid=r['round_id']
    with sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True) as db:
        row=db.execute('select s.data,r.payload from results s join rounds r using(round_id) where s.round_id=? and s.complete and r.state="accepted"',(rid,)).fetchone()
    if not row:
        return
    try:
        native, nhash, nsource=original(day_text,r)
    except FileNotFoundError:
        return
    off=json.loads(row[0])
    official=a.order_frame(off['orders'])
    assert off['score']['pnl_complete'] and not off.get('voided_by')
    assert a.keys(official)==a.keys(a.order_frame(json.loads(row[1])['orders']))
    grid=a.order_frame(native).groupby('delivery_utc')
    f=predict(day,*estimators)
    c=r['order_constraints']
    booked={}
    for k in ['p0','p1','physical_spread']:
        x=f.assign(center=f.da+(f[k]/.45).clip(-35,35))
        booked[k]=orders(x,60,10,c['price_floor_eur_mwh'],c['price_cap_eur_mwh'])
    source_book=V5/'forward'/f'orders-no-trail-{day_text}.parquet'
    assert digest(source_book)==r['no_trail_sha256']
    np.testing.assert_allclose(booked['physical_spread'][['buy','sell','mw']],pd.read_parquet(source_book)[['buy','sell','mw']],rtol=0,atol=1e-6)
    curves=pd.read_parquet(cfile).groupby('delivery_utc')
    result=[]
    for t,g in official.groupby('delivery_utc'):
        px=g.day_ahead_price_eur_mwh.iloc[0]
        settle=g.realised_price_eur_mwh.iloc[0]
        fills=g.groupby('side').filled_mw.sum()
        actual=fills.buy-fills.sell
        observed=a.arrays(g)
        mkt=a.normalize_prices(*curves.get_group(t)[a.CURVES].to_numpy().T)
        res,_=a.validate_reinsertion(mkt,observed,px,(fills.buy,fills.sell))
        same={keys(observed):(px,actual,0.)}
        books={'native':a.arrays(grid.get_group(t))}
        for label,book in booked.items():
            v=book.loc[t]
            books[label]=(v.buy.values,v.sell.values,v.mw.values,v.mw.values)
        for label,v in books.items():
            assert max(v[0]) < min(v[1])
            ident=keys(v)
            if ident not in same:
                cp,(bl,bu),(sl,su)=a.fill_bounds(res,v)
                same[ident]=(cp,bl-sl,(bu-bl+su-sl)*abs(settle-cp))
            cp,net,qu=same[ident]
            cash=net*(settle-cp)
            feedback=.01843*net*(net-actual)
            result.append(dict(day=day_text,t=t,policy=label,net=net,c0=cash,fb1=cash-feedback,fb2=cash-2*feedback,
                               queue=qu,market_spread=settle-px,p0=f.p0[t],p1=f.p1[t],actual=g.pnl_eur.sum(),
                               legacy_verified=f.legacy_verified[t],inputs_sha=f.inputs_sha[t],
                               native_sha=nhash,native_type=nsource,curve_sha=sha(cfile) if t.hour==0 else None))
    return pd.DataFrame(result)


def report(h, out):
    h['gross_s5']=h.fb1-5*h.net.abs()
    h['fb1_author']=h.c0+(h.fb1-h.c0)*(.0187/.01843)
    h['fb2_author']=h.c0+2*(h.fb1_author-h.c0)
    defaults=h.policy.eq('p0')
    b=h[defaults].set_index('t')
    n=h[h.policy.eq('native')].set_index('t')
    for name, ref in [('legacy',b),('native',n)]:
        delta=(h.net-h.t.map(ref.net)).abs()
        h['changed_'+name]=delta
        h['fb1_'+name]=h.fb1-h.t.map(ref.fb1)
        h['fb2_'+name]=h.fb2-h.t.map(ref.fb2)
        for rate in [5,15]:
            h[f's{rate}_{name}']=h['fb1_'+name]-rate*delta
    h.to_parquet(out/'hourly.parquet',index=False)
    amounts=['c0','fb1','fb2','actual','queue','gross_s5','fb1_author','fb2_author']+[k for k in h if k.endswith(('_legacy','_native'))]
    daily=h.groupby(['day','policy'])[amounts].sum().reset_index()
    daily.to_csv(out/'daily.csv',index=False)
    parts={'all':h,'January':h[h.day<'2026-02-01'],'February':h[h.day.between('2026-02-01','2026-02-28')],'March':h[h.day>'2026-02-28'],'March19_30':h[h.day>='2026-03-19'],'verified_legacy':h[h.legacy_verified]}
    rows=[]
    for tag,chunk in parts.items():
        for k,d in chunk.groupby('policy'):
            l=d.groupby('day')[['fb1_legacy','s5_legacy']].sum()
            rows.append(dict(period=tag,policy=k,days=d.day.nunique(),wins_legacy=(l.fb1_legacy>.01).sum(),
                             worst_lift=l.fb1_legacy.min(),exbest2=l.fb1_legacy.sum()-l.fb1_legacy.nlargest(2).sum(),
                             s5_exbest2=l.s5_legacy.sum()-l.s5_legacy.nlargest(2).sum(),**d[amounts].sum().to_dict()))
    pd.DataFrame(rows).to_csv(out/'summary.csv',index=False)
    scores=[]
    for tag,chunk in parts.items():
        u=chunk[chunk.policy.eq('p0')]
        for k in ['p0','p1']:
            yy=u.market_spread
            if len(yy):
                scores.append(dict(period=tag,model=k,hours=len(yy),mean_spread=yy.mean(),mean_forecast=u[k].mean(),
                                   r=yy.corr(u[k]),r2=1-((yy-u[k])**2).sum()/((yy-yy.mean())**2).sum(),
                                   mae=(yy-u[k]).abs().mean(),sign_hit=((u[k]>0)==(yy>0)).mean()))
    pd.DataFrame(scores).to_csv(out/'forecast.csv',index=False)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('first')
    ap.add_argument('last')
    args=ap.parse_args()
    out=DEST/'graded'
    out.mkdir(exist_ok=True,parents=True)
    cache={}
    with threadpool_limits(limits=1):
        for d in pd.date_range(args.first,args.last,tz='UTC'):
            p=out/(str(d.date())+'.parquet')
            if p.exists():
                continue
            if not (V5/'forward'/f'{d.date()}.json').exists() or not curve(str(d.date()),False):
                continue
            current=block(d)
            if current not in cache:
                folder=DEST/str(current.date())
                receipt=folder/'receipt.json'
                if not receipt.exists():
                    continue
                state=json.loads(receipt.read_bytes())
                hp=folder/'heads.pkl';assert digest(hp)==state['regularized_sha']
                cache={current:(load(current)[0],pickle.loads(hp.read_bytes()))}
            res=day_rows(d,cache[current])
            if res is not None:
                res.to_parquet(p,index=False)
                print(d.date(),flush=True)
        results=[pd.read_parquet(p) for p in sorted(out.glob('20??-??-??.parquet'))]
        if results:
            report(pd.concat(results,ignore_index=True),out)
