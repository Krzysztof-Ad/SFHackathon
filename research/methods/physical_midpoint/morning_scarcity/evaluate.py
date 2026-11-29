"""Replay a fixed half-sell guard on the top tenth of recent gate forecast residual load."""
import json
from pathlib import Path
import sqlite3
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'selective_short'))
from books import DATA, DB, SRC, original, sha
from grade import a, curve, keys

OUT=DATA/'morning-local-scarcity'
SIDES=['native','scarce_sell','scarce_buy','all_morning_sell']
FIRST='2025-08-01'
LAST='2026-04-08'


def load_forecasts():
    """Read each delivery forecast only from its own source file with independently verified gate hash and clock."""
    frames=[]
    for receipt in sorted(SRC.glob('20??-??-??.json')):
        day=receipt.stem
        if day>LAST:
            break
        r=json.loads(receipt.read_bytes())
        f=DATA/'gate-inputs'/f'hourly-{day}.parquet'
        if not f.exists() or not r.get('feature_sha256'):
            continue
        assert sha(f)==r['feature_sha256']
        assert pd.Timestamp(r['server_after_book'])<pd.Timestamp(r['deadline'])
        cols=[f'{k}_forecaster_{i}' for k in ['load','wind','solar'] for i in range(1,5)]
        h=pd.read_parquet(f,columns=cols).loc[day]
        q=pd.DataFrame(index=h.index)
        for i in range(1,5):
            q[f'residual_{i}']=h[f'load_forecaster_{i}']-h[f'wind_forecaster_{i}']-h[f'solar_forecaster_{i}']
        q['residual']=q.median(axis=1,skipna=False)
        q['hour']=q.index.tz_convert('Europe/Prague').hour
        q['day']=day
        q['source_sha']=r['feature_sha256']
        q['gate_time']=r['server_after_book']
        frames.append(q[q.hour.between(6,10)].dropna(subset='residual'))
    forecasts=pd.concat(frames).sort_index()
    for hour, group in forecasts.groupby('hour'):
        past=group.residual.shift().rolling(28,min_periods=28)
        forecasts.loc[group.index,'p90']=past.quantile(.90)
        forecasts.loc[group.index,'first_prior_date']=group.day.shift(28)
        forecasts.loc[group.index,'last_prior_date']=group.day.shift()
    forecasts['scarce']=forecasts.residual>forecasts.p90
    return forecasts


def score(day, forecast):
    """Validate the observed book, remove it once, then re-clear native and each predeclared side adjustment."""
    rpath=SRC/f'{day}.json'
    cfile=curve(day,False)
    if not rpath.exists() or not cfile:
        return
    r=json.loads(rpath.read_bytes())
    try:
        v3,nhash,source=original(day,r)
    except FileNotFoundError:
        return
    n=a.order_frame(v3)
    if len(n)!=480 or not np.allclose(n.volume_mw,6):
        return
    with sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True) as db:
        recorded=db.execute('select r.payload,s.data from rounds r join results s using(round_id) where r.round_id=? and r.state="accepted" and s.complete',(r['round_id'],)).fetchone()
    if not recorded:
        return
    req,off=map(json.loads,recorded)
    observed=a.order_frame(off['orders'])
    assert not off.get('voided_by') and off['score']['pnl_complete']
    assert a.keys(observed)==a.keys(a.order_frame(req['orders']))
    groups=pd.read_parquet(cfile).groupby('delivery_utc')
    ns=n.groupby('delivery_utc')
    results=[]
    for t,o in observed.groupby('delivery_utc'):
        posted=a.arrays(o)
        p=o.day_ahead_price_eur_mwh.iloc[0]
        settle=o.realised_price_eur_mwh.iloc[0]
        q=o.groupby('side').filled_mw.sum()
        actual=q.buy-q.sell
        market=a.normalize_prices(*groups.get_group(t)[a.CURVES].to_numpy().T)
        rest,_=a.validate_reinsertion(market,posted,p,(q.buy,q.sell))
        base=a.arrays(ns.get_group(t))
        bp,ap,bq,aq=base
        morning=6<=t.tz_convert('Europe/Prague').hour<=10
        scarce=bool(forecast.scarce.get(t,False))
        assert not scarce or morning
        half_sell=(bp,ap,bq,aq/2)
        half_buy=(bp,ap,bq/2,aq)
        books=[base,half_sell if scarce else base,half_buy if scarce else base,half_sell if morning else base]
        cache={keys(posted):(p,actual,float(q.buy),float(q.sell),0.)}
        for label,book in zip(SIDES,books):
            key=keys(book)
            if key not in cache:
                px,(bl,bu),(sl,su)=a.fill_bounds(rest,book)
                cache[key]=px,bl-sl,bl,sl,(bu-bl+su-sl)*abs(settle-px)
            px,net,buy,sell,que=cache[key]
            cash=net*(settle-px)
            response=.01843*net*(net-actual)
            results.append(dict(t=t,day=day,policy=label,net=net,actual=o.pnl_eur.sum(),buys=buy,sells=sell,
                                cash=cash,fb1=cash-response,fb2=cash-2*response,queue=que,market_spread=settle-p,
                                morning=morning,scarce=scarce,residual=forecast.residual.get(t,np.nan),
                                p90=forecast.p90.get(t,np.nan),native_sha=nhash,native_source=source))
    return pd.DataFrame(results)


def summary(h):
    """Summarise each predeclared era, keeping unchanged days and charging stress only on changed net MWh."""
    n=h[h.policy.eq('native')].set_index('t')
    h['changed']=(h.net-h.t.map(n.net)).abs()
    h['changed_sells']=h.sells-h.t.map(n.sells)
    for metric in ['cash','fb1','fb2']:
        h['delta_'+metric]=h[metric]-h.t.map(n[metric])
    for rate in [5,15]:
        h[f'stress{rate}']=h.delta_fb1-rate*h.changed
    fields=['cash','fb1','fb2','delta_cash','delta_fb1','delta_fb2','stress5','stress15','changed','changed_sells','queue','actual']
    h.to_parquet(OUT/'hourly.parquet',index=False)
    daily=h.groupby(['day','policy'])[fields].sum().reset_index()
    daily.to_csv(OUT/'daily.csv',index=False)
    periods={'all':(FIRST,LAST),'Aug–Sep':(FIRST,'2025-09-30'),'Oct–Nov':('2025-10-01','2025-11-30'),
             'Dec–Jan':('2025-12-01','2026-01-31'),'February':('2026-02-01','2026-02-28'),
             'March':('2026-03-01','2026-03-31'),'April 1–8':('2026-04-01',LAST)}
    rows=[]
    for tag,(lo,hi) in periods.items():
        subset=h[h.day.between(lo,hi)]
        for name,x in subset.groupby('policy'):
            d=x.groupby('day')[['delta_fb1','stress5']].sum()
            sel=x[x.scarce]
            moved=x[x.changed>.001]
            rows.append(dict(period=tag,policy=name,days=len(d),eligible_hours=x.p90.notna().sum(),scarce_hours=len(sel),
                             scarce_days=sel.day.nunique(),changed_hours=len(moved),average_scarce_spread=sel.market_spread.mean(),
                             positive_scarce=(sel.market_spread>0).mean(),mean_changed_spread=moved.market_spread.mean(),
                             wins=(d.delta_fb1>.01).sum(),losses=(d.delta_fb1<-.01).sum(),worst=d.delta_fb1.min(),
                             ex2=d.delta_fb1.sum()-d.delta_fb1.nlargest(2).sum(),
                             stress5_ex2=d.stress5.sum()-d.stress5.nlargest(2).sum(),**x[fields].sum().to_dict()))
    pd.DataFrame(rows).to_csv(OUT/'summary.csv',index=False)


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    forecasts=load_forecasts()
    forecasts.to_parquet(OUT/'gate-forecasts.parquet')
    all_hours=[]
    for day in sorted(set(forecasts.day)):
        if day<FIRST:
            continue
        h=score(day,forecasts)
        if h is not None:
            all_hours.append(h)
    summary(pd.concat(all_hours,ignore_index=True))
