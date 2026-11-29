"""Reclear the same fixed V3 ladders at 60/180 MW against archived or stripped live curves."""
import argparse,json,os,sqlite3,sys,time
from pathlib import Path
import numpy as np,pandas as pd
REPLAY=Path(os.environ.get('SFH_AUCTION_REPO','/Users/krzysztof/.codex/worktrees/cf53/SFHackathon'))
sys.path.insert(0,str(REPLAY/'research/methods'));import score_wider_phase as auc
DATA=Path('/private/tmp/sfh-thermal-gate');ROOT=DATA/'buffer180-fixed';ROOT.mkdir(exist_ok=True)
NATIVE=Path.home()/'.local/state/sfhackathon/research/auction-allocation-20261128/phase3-paper'
LEDGER=Path.home()/'.local/state/sfhackathon/live/ledger.sqlite3'
ARCHIVE=next((Path.home()/'.cache/sfhackathon/history').glob('*/day_ahead_curves'))
FROZEN=Path(__file__).resolve().parent/'archive-v3.parquet'
GRID=np.linspace(0,1,10);NATIVE_OFFSETS=4.5+30.5*GRID**1.35;FB=.01843
parameters=[(cap,b,s,1.35,'equal') for cap in [60,180] for b in [4.5,2.5,2.,1.5,1.] for s in [30.5,22.,14.]]
parameters.extend((cap,4.5,30.5,p,w) for cap in [60,180] for p,w in [(1.65,'equal'),(1.35,'front'),(1.35,'back')])
config=pd.DataFrame(parameters,columns=['cap','buffer','span','power','weights'])
offsets=np.array([b+s*GRID**p for cap,b,s,p,w in parameters]);move=NATIVE_OFFSETS-offsets
profile=np.array([9.,8.4,7.8,6.9,6.,5.4,4.8,4.2,3.9,3.6])
vol=np.array([np.full(10,cap/10) if w=='equal' else (profile if w=='front' else profile[::-1])*cap/60 for cap,b,s,p,w in parameters])
base={cap:parameters.index((cap,4.5,30.5,1.35,'equal')) for cap in [60,180]}
FIELDS=['hours','cash','fb1','fb2','mwh','changed_mwh','gross5','queue_eur','reference_180_minus_3x60']
def batch(curve,bid,ask,settle,qactual,reference=None):
    """Find the discrete clearing tick of each alternative on a shared price grid and bound tied fills."""
    p,s,d=curve;bi=(bid[None,:]+move).round(4).clip(-500,1200);se=(ask[None,:]-move).round(4).clip(-500,1200)
    grid=np.unique(np.r_[p,bi.ravel(),se.ravel()]);s0=np.r_[0.,s][np.searchsorted(p,grid,side='right')];d0=np.r_[d,0.][np.searchsorted(p,grid,side='left')];above=np.r_[d0[1:],0.]
    lo=np.zeros(len(bi),dtype=int);hi=np.full(len(bi),len(grid)-1,dtype=int)
    while np.any(lo<hi):
        mid=(lo+hi)//2;px=grid[mid,None]
        cross=s0[mid]+np.sum((se<=px)*vol,axis=1)+1e-8>=above[mid]+np.sum((bi>px)*vol,axis=1)
        hi=np.where(cross,mid,hi);lo=np.where(cross,lo,mid+1)
    px=grid[lo];buy=(vol*(bi>px[:,None])).sum(axis=1);sell=(vol*(se<px[:,None])).sum(axis=1)
    bt=(vol*(bi==px[:,None])).sum(axis=1);at=(vol*(se==px[:,None])).sum(axis=1)
    volume=np.minimum(s0[lo]+sell+at,d0[lo]+buy+bt)
    b=buy+np.clip(volume-d0[lo]-buy,0,bt);a=sell+np.clip(volume-s0[lo]-sell,0,at)
    bu=buy+np.clip(volume-above[lo]-buy,0,bt);au=sell+np.clip(volume-np.r_[0.,s0[:-1]][lo]-sell,0,at)
    if reference is not None:
        k=base[60]
        if np.allclose(bi[k],reference[3][0],rtol=0,atol=.00001) and np.allclose(se[k],reference[3][1],rtol=0,atol=.00001) and np.allclose(vol[k],reference[3][2]):
            op,ob,oa,_=reference
            assert abs(px[k]-op)<=auc.PRICE_TOL and b[k]-.003<=ob<=bu[k]+.003 and a[k]-.003<=oa<=au[k]+.003
            px[k],b[k],a[k],bu[k],au[k]=op,ob,oa,ob,oa
    net=b-a;cash=net*(settle-px);qcost=FB*net*(net-qactual);fb=cash-qcost;idxbase=np.where(config.cap==60,base[60],base[180])
    return np.array([np.ones_like(cash),cash,fb,cash-2*qcost,b+a,np.abs(net-net[idxbase]),cash-5*(b+a),(bu-b+au-a)*np.abs(settle-px),np.full(len(cash),fb[base[180]]-3*fb[base[60]])]).T

def live(ds,on_hour=None):
    """Strip the actually accepted 60 MW team book then price the full simulated size/shape grid."""
    nf=NATIVE/f'ladders-{ds}.json'
    if not nf.exists():nf=ROOT/'router'/'native'/f'ladders-{ds}.json'
    end=(pd.Timestamp(ds)+pd.Timedelta(days=1)).date();cv=DATA/f'curves-{ds}-{end}.parquet'
    if not cv.exists():cv=ROOT/'router'/'curves'/cv.name
    if not nf.exists() or not cv.exists():return
    nr=json.loads(nf.read_bytes());rid=nr['round_id'];native=auc.order_frame(nr['full_v3']);caps=nr['order_constraints']
    if caps['max_buy_mw_per_product']!=60 or len(native)!=480:return
    with sqlite3.connect(LEDGER.as_uri()+'?mode=ro',uri=True) as c:
        x=c.execute('select r.payload,s.data from rounds r join results s using(round_id) where r.round_id=? and r.state="accepted" and s.complete=1',(rid,)).fetchone()
    if not x:return
    req,off=json.loads(x[0]),json.loads(x[1]);h=auc.order_frame(off['orders'])
    assert not off.get('voided_by') and off['score']['pnl_complete'] and auc.keys(h)==auc.keys(auc.order_frame(req['orders']))
    ns=dict(tuple(native.groupby('delivery_utc')));cs=pd.read_parquet(cv).groupby('delivery_utc')
    result=np.zeros((len(config),len(FIELDS)))
    for t,o in h.groupby('delivery_utc'):
        market=auc.normalize_prices(*cs.get_group(t)[auc.CURVES].to_numpy().T);orig=auc.arrays(o);fills=o.groupby('side').filled_mw.sum();op=o.day_ahead_price_eur_mwh.iloc[0];settle=o.realised_price_eur_mwh.iloc[0]
        residual,_=auc.validate_reinsertion(market,orig,op,(fills.buy,fills.sell));n=ns[t];b,a,_,_=auc.arrays(n);b=np.sort(b)[::-1];a=np.sort(a)
        actual_b,actual_a,actual_bmw,_=orig;idx=np.argsort(-actual_b);ref=(op,fills.buy,fills.sell,(actual_b[idx],np.sort(actual_a),actual_bmw[idx]))
        values=batch(residual,b,a,settle,fills.buy-fills.sell,ref)
        result+=values
        if on_hour is not None:on_hour(t,values,o.pnl_eur.sum())
    return result

def archive(month,labels,before_day=None):
    """Price against original 2024 background curves with zero actual team orders."""
    out={};file=ARCHIVE/f'{month}.parquet'
    previous=None
    for t,g in pd.read_parquet(file).groupby('delivery_utc'):
        if t not in labels.index:continue
        if before_day is not None and t.date()!=previous:
            before_day(str(t.date()));previous=t.date()
        v=labels.loc[t];center=.5*(v.v3_buy+v.v3_sell);curve=auc.normalize_prices(*g[auc.CURVES].to_numpy().T)
        val=batch(curve,(center-NATIVE_OFFSETS).round(4),(center+NATIVE_OFFSETS).round(4),v.clearing+v.spread,0)
        key=str(t.date());out[key]=out.get(key,0)+val
    return out

def persist(ds,result,dest):
    p=dest/f'{ds}.csv';d=config.copy()
    for i,k in enumerate(FIELDS):d[k]=result[:,i]
    d.insert(0,'day',ds);d.to_csv(p,index=False)
if __name__=='__main__':
    args=argparse.ArgumentParser();args.add_argument('mode',choices=['archive','live']);a=args.parse_args();dest=ROOT/a.mode;dest.mkdir(exist_ok=True)
    if a.mode=='archive':
        labels=pd.read_parquet(FROZEN);labels.index=pd.to_datetime(labels.delivery_utc,utc=True);labels=labels.dropna(subset=['clearing','spread','v3_buy','v3_sell'])
        for m in pd.period_range('2024-01','2024-12',freq='M'):
            for ds,day in archive(str(m),labels).items():persist(ds,day,dest)
            print(m,flush=True)
    else:
        for start,end in [('2026-01-01','2026-01-12'),('2025-12-01','2025-12-31'),('2025-10-01','2025-11-30'),('2025-08-01','2025-09-30')]:
            for ds in pd.date_range(start,end).strftime('%Y-%m-%d'):
                if (dest/f'{ds}.csv').exists():continue
                res=live(ds)
                if res is not None:persist(ds,res,dest)
            print(start,end,flush=True)
