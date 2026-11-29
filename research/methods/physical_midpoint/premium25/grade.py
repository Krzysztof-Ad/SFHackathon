"""Grade the premium correction and its native, opposite and whole-price controls on published curves."""
import argparse,hashlib,json,sqlite3,sys,time
from pathlib import Path
import pandas as pd
from books import ROOT,OUT,REG,DATA,FIRST,LAST,build,sha
LEDGER=Path.home()/'.local/state/sfhackathon/live/ledger.sqlite3'
REPLAY=Path('/Users/krzysztof/.codex/worktrees/cf53/SFHackathon')
sys.path.insert(0,str(REPLAY/'research/methods'));import score_wider_phase as auc

def score(day,forward):
    """Require original source hashes and equal-clearing reconstruction before alternative fills."""
    rid=None
    if forward:
        path=OUT/f'{day}.json';order=OUT/f'{day}.orders.json'
        if not path.exists():return
        r=json.loads(path.read_bytes());design=REG.with_name('supplemental-registration.json') if day=='2026-02-01' else REG
        assert r['registration_sha']==sha(design) and r['orders_sha']==sha(order) and pd.Timestamp(r['after'])<pd.Timestamp(r['deadline'])
        hp=OUT/f'{day}.components.parquet';z=None if not hp.exists() else pd.read_parquet(hp)
        if z is not None:assert sha(hp)==r['native_heads_sha']
        variants,proof,detail=build(day,z);assert variants==json.loads(order.read_bytes()) and detail['using']==r['using']
        assert proof['round_id']==r['round_id'];rid=r['round_id']
    else:
        z=pd.read_parquet(ROOT/'historical'/f'{day}.parquet')
        variants,proof,detail=build(day,z);rid=proof['round_id']
    cv=DATA/f"curves-{day}-{(pd.Timestamp(day)+pd.Timedelta(days=1)).date()}.parquet"
    if not cv.exists():return
    with sqlite3.connect(LEDGER.as_uri()+'?mode=ro',uri=True) as c:
        row=c.execute('select r.payload,s.data,s.complete from rounds r join results s using(round_id) where r.round_id=? and r.state="accepted"',(rid,)).fetchone()
    if not row or not row[2]:return
    req,off=json.loads(row[0]),json.loads(row[1]);assert not off.get('voided_by') and off['score']['pnl_complete']
    h=auc.order_frame(off['orders']);assert auc.keys(h)==auc.keys(auc.order_frame(req['orders']))
    vs={k:dict(tuple(auc.order_frame(v).groupby('delivery_utc'))) for k,v in variants.items()};curves=pd.read_parquet(cv).groupby('delivery_utc');res=[]
    physical=pd.read_parquet(DATA/'v5/forward'/f'forecast-{day}.parquet').physical_spread
    for t,act in h.groupby('delivery_utc'):
        obs=act.day_ahead_price_eur_mwh.iloc[0];settle=act.realised_price_eur_mwh.iloc[0];f=act.groupby('side').filled_mw.sum()
        mk=auc.normalize_prices(*curves.get_group(t)[auc.CURVES].to_numpy().T);resid,_=auc.validate_reinsertion(mk,auc.arrays(act),obs,(f.buy,f.sell))
        for name,lu in vs.items():
            v=lu[t];official=auc.keys(v)==auc.keys(act)
            if official:cp=obs;b=f.buy;s=f.sell;unc=0
            else:cp,(b,bu),(s,su)=auc.fill_bounds(resid,auc.arrays(v));unc=(bu-b+su-s)*abs(settle-cp)
            pnl=act.pnl_eur.sum() if official else (b-s)*(settle-cp)
            res.append(dict(t=t,day=day,book=name,net=b-s,cash=pnl,actual=act.pnl_eur.sum(),official_net=f.buy-f.sell,official_spread=settle-obs,
                            physical=physical.loc[t],native_spread=None if z is None else z.native_spread.loc[t],verified=detail['using'],queue=unc))
    return pd.DataFrame(res)
def report(h,where,forward):
    """Aggregate by prospectively fixed halves or prespecified chronological historical blocks."""
    native=h[h.book.eq('native')].set_index('t');q=h[h.book.eq('whole_price')].set_index('t');reverse=h[h.book.eq('reverse')].set_index('t')
    for key,b in [('native',native),('q25',q),('reverse',reverse)]:
        h['lift_'+key]=h.cash-h.t.map(b.cash);d=(h.net-h.t.map(b.net)).abs();h['stress5_'+key]=h['lift_'+key]-5*d;h['stress15_'+key]=h['lift_'+key]-15*d
    h.to_parquet(where/'hourly.parquet',index=False)
    fields=['cash','actual','queue']+[k for k in h if k.startswith(('lift_','stress5_','stress15_'))]
    days=h.groupby(['day','book','verified'])[fields].sum().reset_index();days.to_csv(where/'daily.csv',index=False)
    sets={'all':days}
    if forward:sets.update(first6=days[days.day<='2026-01-25'],last6=days[days.day>'2026-01-25'])
    else:sets.update({k:d for k,d in days.groupby(days.day.str[:7])})
    totals=[]
    for period,d in sets.items():
        for k,b in d.groupby('book'):
            totals.append(dict(period=period,book=k,days=len(b),verified=int(b.verified.sum()),wins=(b.lift_native>.01).sum(),worst=b.lift_native.min(),drop_best=b.lift_native.sum()-b.lift_native.max(),**b[fields].sum().to_dict()))
    pd.DataFrame(totals).to_csv(where/'totals.csv',index=False)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--forward',action='store_true');a.add_argument('--supplement',action='store_true');a.add_argument('--watch',action='store_true');args=a.parse_args()
    if args.supplement:args.forward=True
    where=ROOT/('supplement-grades' if args.supplement else 'forward-grades' if args.forward else 'historic-grades');where.mkdir(exist_ok=True)
    while True:
        paths=list(pd.date_range(FIRST,LAST).strftime('%Y-%m-%d')) if args.forward else [p.stem for p in sorted((ROOT/'historical').glob('*.parquet'))]
        if args.supplement:paths=['2026-02-01']
        parts=[]
        for day in paths:
            p=where/f'{day}.parquet'
            if not p.exists():
                x=score(day,args.forward)
                if x is None:continue
                x.to_parquet(p,index=False)
            parts.append(pd.read_parquet(p))
        if parts:report(pd.concat(parts,ignore_index=True),where,args.forward)
        if not args.watch or (args.forward and (where/f'{paths[-1]}.parquet').exists()) or len(parts)==36:break
        time.sleep(7)
