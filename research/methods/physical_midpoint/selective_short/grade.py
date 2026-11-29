"""Reconcile one-rung short, long and placebo choices against original full physical and native policies."""
import argparse,json,os,sqlite3,sys,time
from pathlib import Path
import numpy as np,pandas as pd
from books import DATA,OUT,SRC,HERE,FIRST,LAST,REG,DB,generate,sha
AUCTION=Path(os.environ.get('SFH_AUCTION_METHODS', HERE.parents[2]))
if not (AUCTION/'score_wider_phase.py').exists():
    AUCTION=Path.home()/'.codex/worktrees/cf53/SFHackathon/research/methods'
sys.path.insert(0,str(AUCTION))
import score_wider_phase as a
sys.path.append(str(HERE.parent));from grade_live_ladder import curve_file
COEF=pd.read_csv(HERE.parent/'public_gate_exposures/coefficients.csv').query('model=="features" and team!="2Good2BeTrue"').set_index('team')
def curve(day,forward):
    d=pd.Timestamp(day,tz='UTC');fn=f'curves-{day}-{(d+pd.Timedelta(days=1)).date()}.parquet'
    for root in [DATA,DATA/'buffer180-fixed/router/curves',OUT/'curves']:
        f=root/fn
        if f.exists():return f
    if forward:
        root=OUT/'curves';root.mkdir(exist_ok=True);return curve_file(d,DATA,root,a)
def keys(x):
    b,s,bq,sq=x
    return tuple(sorted(zip(b,bq))),tuple(sorted(zip(s,sq)))
def one(day,forward):
    f=SRC/f'{day}.json'
    if not f.exists():return
    proof=json.loads(f.read_bytes());rid=proof['round_id']
    with sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True) as c:
        o=c.execute('select r.payload,s.data,s.complete from rounds r join results s using(round_id) where r.round_id=? and r.state="accepted"',(rid,)).fetchone()
    if not o or not o[2]:return
    cv=curve(day,forward)
    if cv is None:return
    try:b,dec,r,source=generate(day)
    except FileNotFoundError:return
    if forward:
        path=OUT/f'{day}.json';of=OUT/f'{day}.orders.json'
        if not path.exists():return
        j=json.loads(path.read_bytes());assert j['round']==rid and j['registration_sha']==sha(REG) and j['orders_sha']==sha(of)
        assert pd.Timestamp(j['server_time'])<pd.Timestamp(j['deadline']) and j['moves']==dec and all(j[k]==v for k,v in source.items())
        saved=json.loads(of.read_bytes());assert all([v.tolist() for v in book]==saved[str(t)][model] for t,variants in b.items() for model,book in variants.items())
    request,official=json.loads(o[0]),json.loads(o[1]);obs=a.order_frame(official['orders']);assert not official.get('voided_by') and official['score']['pnl_complete'] and a.keys(obs)==a.keys(a.order_frame(request['orders']))
    marks=pd.DataFrame(dec).set_index('t');median_da=marks.da.median();curves=pd.read_parquet(cv).groupby('delivery_utc');out=[]
    for t,g in obs.groupby('delivery_utc'):
        px=g.day_ahead_price_eur_mwh.iloc[0];st=g.realised_price_eur_mwh.iloc[0];fill=g.groupby('side').filled_mw.sum();ob=a.arrays(g);obkey=keys(ob);q0=fill.buy-fill.sell;origcash=g.pnl_eur.sum()
        mk=a.normalize_prices(*curves.get_group(t)[a.CURVES].to_numpy().T);res,_=a.validate_reinsertion(mk,ob,px,(fill.buy,fill.sell));cache={obkey:(px,q0,origcash,0.)}
        d=marks.loc[str(t)].to_dict();block=['00_05','06_11','12_17','18_23'][t.hour//6]
        peer=float(np.median(COEF[block]+COEF.v5_spread*np.clip(d['physical']/20,-1,1)+COEF.relative_da*np.clip((d['da']-median_da)/35,-1,1))) if day>='2025-10-01' else np.nan
        for name,v in b[t].items():
            k=keys(v)
            if k not in cache:
                cp,(bl,bu),(sl,su)=a.fill_bounds(res,v);net=bl-sl;cache[k]=(cp,net,net*(st-cp),(bu-bl+su-sl)*abs(st-cp))
            cp,net,cash,unc=cache[k]
            out.append(dict(day=day,t=t,book=name,cash=cash,net=net,fb=cash-.01843*net*(net-q0),actual=origcash,queue=unc,spread=st-px,clear=px,estimated_peer_net=peer,**d))
    return pd.DataFrame(out)
def report(z,dest,forward):
    h=z.copy();native=h[h.book.eq('native')].set_index('t');rv=h[h.book.eq('reverse')].set_index('t');fv=h[h.book.eq('v5')].set_index('t')
    h['lift']=h.fb-h.t.map(native.fb);h['cash_lift']=h.cash-h.t.map(native.cash);h['changed']=(h.net-h.t.map(native.net)).abs();h['stress5']=h.lift-5*h.changed;h['stress15']=h.lift-15*h.changed;h['vs_reverse']=h.fb-h.t.map(rv.fb);h['vs_full']=h.fb-h.t.map(fv.fb)
    h.to_parquet(dest/'hourly.parquet',index=False);fields=['cash','fb','actual','lift','cash_lift','changed','stress5','stress15','vs_reverse','vs_full','queue']
    day=h.groupby(['day','book'])[fields].sum().reset_index();day.to_csv(dest/'daily.csv',index=False);blocks={'all':h}
    if forward:blocks.update(first6=h[h.day<='2026-03-24'],last6=h[h.day>'2026-03-24'])
    else:blocks.update(aug_sep=h[h.day<'2025-10-01'],oct_nov=h[h.day.between('2025-10-01','2025-11-30')],dec_jan12=h[h.day.between('2025-12-01','2026-01-12')],jan13_feb26=h[h.day>'2026-01-12'])
    rows=[];sel=[]
    for period,g in blocks.items():
        for policy,b in g.groupby('book'):
            daily=b.groupby('day').lift.sum();daily5=b.groupby('day').stress5.sum()
            rows.append(dict(period=period,policy=policy,days=len(daily),wins=(daily>.01).sum(),losses=(daily<-.01).sum(),worst=daily.min(),exbest2=daily.sum()-daily.nlargest(2).sum(),stress5_exbest2=daily5.sum()-daily5.nlargest(2).sum(),**b[fields].sum().to_dict()))
        for side,sign in [('short',-1),('long',1)]:
            q=g[g.book.eq(side)]
            for what,b in [('all_physical_extremes',q[q.physical*sign>15]),('selected_weak_native',q[q[side]]),('selected_and_peer_extreme',q[q[side]&(q.estimated_peer_net*sign>=15)]),('selected_any_fill_change',q[q[side]&(q.changed>.002)])]:
                if not len(b):continue
                sel.append(dict(period=period,side=side,subset=what,hours=len(b),sign_hit=(b.spread*sign>0).mean(),mean_spread=b.spread.mean(),mean_physical=b.physical.mean(),changed=b.changed.sum(),lift=b.lift.sum(),stress5=b.stress5.sum()))
    pd.DataFrame(rows).to_csv(dest/'summary.csv',index=False);pd.DataFrame(sel).to_csv(dest/'selections.csv',index=False)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--forward',action='store_true');ap.add_argument('--watch',action='store_true');args=ap.parse_args();dest=OUT/('forward-grades' if args.forward else 'historical');dest.mkdir(exist_ok=True)
    while True:
        ds=pd.date_range(FIRST,LAST) if args.forward else pd.date_range('2025-08-01','2026-02-26');parts=[]
        for t in ds:
            day=str(t.date());f=dest/f'{day}.parquet'
            if not f.exists():
                z=one(day,args.forward)
                if z is not None:z.to_parquet(f,index=False)
            if f.exists():parts.append(pd.read_parquet(f))
        if parts:report(pd.concat(parts,ignore_index=True),dest,args.forward)
        if not args.watch or (dest/f'{LAST}.parquet').exists():break
        time.sleep(10)
