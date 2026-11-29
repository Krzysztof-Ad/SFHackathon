"""Replay bounded signed center accelerations and internal sizing on actual residual auction curves."""
import argparse,json,sqlite3,sys
from pathlib import Path
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'selective_short'))
from books import DATA, DB, SRC, original
from grade import a, curve, keys

DEST=DATA/'strong-signal'
ARCHIVE=next((Path.home()/'.cache/sfhackathon/history').glob('*/day_ahead_curves'))
CAPS=(60,180)
SPECS=[('native',15,0,0,0),('power135',15,1.35,0,0),('linear',15,1,0,0),
       ('fixed10',15,-10,0,0),('fixed20',15,-20,0,0),('reverse',15,-1,0,0),
       ('power120',15,1.2,0,0),('power150',15,1.5,0,0),
       ('tau12_p120',12,1.2,0,0),('tau12_p135',12,1.35,0,0),('tau12_p150',12,1.5,0,0),
       ('volume30',15,0,.30,0),('volume40',15,0,.40,0),('volume50',15,0,.50,0),('taper',15,0,1,0),
       ('power135_volume40',15,1.35,.40,0),('power135_vol40_opp10',15,1.35,.40,10),
       ('power135_vol40_opp20',15,1.35,.40,20)]
TAPER=np.linspace(2,.4,10)
OFF=4.5+30.5*np.linspace(0,1,10)**1.35


def volumes(cap, fraction):
    """Allocate capacity to a 10-rung linear taper, or reserve a given fraction in the first two rungs."""
    if fraction==0:
        return np.full(10,cap/10)
    w=TAPER/TAPER.sum() if fraction==1 else np.r_[fraction*TAPER[:2]/TAPER[:2].sum(),(1-fraction)*TAPER[2:]/TAPER[2:].sum()]
    raw=cap*1000*w
    v=np.floor(raw)
    v[np.argsort(-(raw-v),kind='stable')[:int(cap*1000-v.sum())]]+=1
    return v/1000


def books(bid,ask,signal):
    """Build normalized nonlinear, linear/fixed, volume-only and combined books covering both signs."""
    bids=[];asks=[];buy=[];sell=[]
    for cap in CAPS:
        native=volumes(cap,0)
        for _,tau,p,f,opp in SPECS:
            mag=abs(signal)
            up=signal>0
            if mag<=tau:
                p=f=opp=0
            ramp=max(mag-tau,0)/10
            delta=0 if p==0 else -p if p in [-10,-20] else -min(20,10*ramp**1.35) if p==-1 else min(20,10*ramp**p)
            delta*=np.sign(signal)
            bids.append(np.clip(bid+delta-(opp if not up else 0),-500,1200).round(4))
            asks.append(np.clip(ask+delta+(opp if up else 0),-500,1200).round(4))
            buy.append(volumes(cap,f) if up and f else native)
            sell.append(volumes(cap,f) if not up and f else native)
    return [np.array(x) for x in (bids,asks,buy,sell)]


def clear_batch(curves,bids,asks,buy,sell):
    """Binary-search the uniform clearing price on a shared tick grid, giving queue bounds at equal limits."""
    p,ss,dd=curves
    g=np.unique(np.r_[p,bids.ravel(),asks.ravel()])
    s=np.r_[0.,ss][np.searchsorted(p,g,side='right')]
    d=np.r_[dd,0.][np.searchsorted(p,g,side='left')]
    down=np.r_[d[1:],0.]
    lo=np.zeros(len(bids),int);hi=np.full(len(bids),len(g)-1,int)
    while np.any(lo<hi):
        m=(lo+hi)//2
        ticks=g[m,None]
        cross=s[m]+(sell*(asks<=ticks)).sum(1)+1e-8 >= down[m]+(buy*(bids>ticks)).sum(1)
        hi=np.where(cross,m,hi);lo=np.where(cross,lo,m+1)
    price=g[lo]
    tick=price[:,None]
    b=(buy*(bids>tick)).sum(1);bt=(buy*(bids==tick)).sum(1)
    a0=(sell*(asks<tick)).sum(1);at=(sell*(asks==tick)).sum(1)
    vol=np.minimum(s[lo]+a0+at,d[lo]+b+bt)
    filled_b=b+np.clip(vol-d[lo]-b,0,bt)
    filled_a=a0+np.clip(vol-s[lo]-a0,0,at)
    top_b=b+np.clip(vol-down[lo]-b,0,bt); top_a=a0+np.clip(vol-np.r_[0.,s[:-1]][lo]-a0,0,at)
    return price,filled_b,filled_a,top_b,top_a


def evaluate(rows,t,market,bid,ask,signal,mark,settle,qactual,official=None):
    """Store each policy's cash, achieved signed exposure and feedback-adjusted cash on the same hour."""
    bs,ss,bq,sq=books(bid,ask,signal)
    px,b,s,bu,su=clear_batch(market,bs,ss,bq,sq)
    if official is not None:
        key,ob,oa=official
        for i in range(len(SPECS)):
            if keys((bs[i],ss[i],bq[i],sq[i])) == key:
                assert abs(px[i]-mark)<=a.PRICE_TOL and b[i]-.003<=ob<=bu[i]+.003 and s[i]-.003<=oa<=su[i]+.003
                px[i],b[i],s[i],bu[i],su[i]=mark,ob,oa,ob,oa
    net=b-s;cash=net*(settle-px);feedback=.01843*net*(net-qactual)
    n0=np.repeat(net[::len(SPECS)],len(SPECS))
    rows.append(np.column_stack((np.full(len(px),t.timestamp()),np.full(len(px),signal),np.full(len(px),settle-mark),
                                  net,cash,cash-feedback,cash-2*feedback,abs(net-n0),(bu-b+su-s)*abs(settle-px))))


def dataset(rows,name):
    """Persist a compressed complete hourly panel with stable cap and policy labels."""
    x=pd.DataFrame(np.concatenate(rows),columns=['t','signal','spread','net','c0','fb1','fb2','changed','queue'])
    x.t=pd.to_datetime(x.t,unit='s',utc=True)
    x['cap']=np.tile(np.repeat(CAPS,len(SPECS)),len(rows))
    x['policy']=pd.Categorical(np.tile([s[0] for s in SPECS],len(rows)*len(CAPS)))
    x.to_parquet(DEST/f'{name}.parquet',index=False)


def archived():
    z=pd.concat([pd.read_parquet(f) for f in sorted(DEST.glob('heads-*.parquet'))])
    z=z[z.groupby(z.index.normalize()).signal.transform('size').eq(24)]
    archive=[]
    for path in sorted(ARCHIVE.glob('2024-??.parquet')):
        for t,curves in pd.read_parquet(path).groupby('delivery_utc'):
            if t not in z.index: continue
            h=z.loc[t]
            market=a.normalize_prices(*curves[a.CURVES].to_numpy().T)
            evaluate(archive,t,market,(h.center-OFF).round(4),(h.center+OFF).round(4),h.signal,h.clear,h.clear+h.realised_spread,0)
        print('archive',path.stem,flush=True)
    dataset(archive,'archive')


def rival():
    candidates={p.stem:p for p in (DATA/'premium25/historical').glob('*.parquet')}
    candidates.update({p.name[:10]:p for p in (DATA/'premium25/forward').glob('*.components.parquet')})
    rows=[];coverage=[]
    for day,source in sorted(candidates.items()):
        ref=pd.read_parquet(source)
        proof=SRC/f'{day}.json'
        cv=curve(day,False)
        if not proof.exists() or not cv:continue
        j=json.loads(proof.read_bytes())
        try:native,sha,kind=original(day,j)
        except FileNotFoundError:continue
        n=a.order_frame(native)
        if len(n)!=480 or not np.allclose(n.volume_mw,6):continue
        gr=n.groupby('delivery_utc')
        center=(n[n.side=='buy'].groupby('delivery_utc').price_eur_mwh.max()+n[n.side=='sell'].groupby('delivery_utc').price_eur_mwh.min())/2
        err=(center-ref.center).abs().max()
        if len(ref)!=24 or not ref.index.equals(center.index) or err>.000051:continue
        with sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True) as db:
            o=db.execute('select r.payload,s.data from rounds r join results s using(round_id) where r.round_id=? and r.state="accepted" and s.complete',(j['round_id'],)).fetchone()
        if not o:continue
        req,off=map(json.loads,o);ob=a.order_frame(off['orders'])
        assert not off.get('voided_by') and off['score']['pnl_complete'] and a.keys(ob)==a.keys(a.order_frame(req['orders']))
        markets=pd.read_parquet(cv).groupby('delivery_utc')
        for t,g in ob.groupby('delivery_utc'):
            market=a.normalize_prices(*markets.get_group(t)[a.CURVES].to_numpy().T)
            actual=a.arrays(g)
            fills=g.groupby('side').filled_mw.sum();px=g.day_ahead_price_eur_mwh.iloc[0];settle=g.realised_price_eur_mwh.iloc[0]
            residual,_=a.validate_reinsertion(market,actual,px,(fills.buy,fills.sell))
            b,s,_,_=a.arrays(gr.get_group(t))
            evaluate(rows,t,residual,np.sort(b)[::-1],np.sort(s),ref.native_spread[t],px,settle,fills.buy-fills.sell,(keys(actual),fills.buy,fills.sell))
        coverage.append(dict(day=day,native_type=kind,native_sha=sha,center_error=err,source=source.name))
    pd.DataFrame(coverage).to_csv(DEST/'rival-sources.csv',index=False)
    dataset(rows,'rival')


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('mode',choices=['archive','rival'])
    archived() if ap.parse_args().mode=='archive' else rival()
