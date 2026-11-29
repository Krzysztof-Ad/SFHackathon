"""Grade registered evening/full/native portfolios on identical published auctions and peer windows."""
import argparse,hashlib,json,sqlite3,sys,time
from pathlib import Path
import pandas as pd
from capture import BASE,FIRST,LAST,OUT,books,sha,HERE
LEDGER=Path.home()/'.local/state/sfhackathon/live/ledger.sqlite3'
BOARD=Path('/private/tmp/sfh-top3-board')
TEAMS=['2Good2BeTrue','aLLMighty aLLMonds','gex','Els Quantre Fantàstics']

def score(day,auction):
    """Remove the accepted book and re-clear all three portfolios against identical other orders."""
    cutoff=pd.Timestamp(day)+pd.Timedelta(days=1);curve=BASE/f'curves-{day}-{cutoff.date()}.parquet'
    rf=OUT/f'{day}.json';orderfile=OUT/f'{day}.orders.json'
    if not rf.exists() or not curve.exists():return
    r=json.loads(rf.read_bytes())
    assert sha(orderfile)==r['orders_sha256'] and r['registration_sha256']==sha(HERE/'registration.json')
    assert pd.Timestamp(r['before'])<=pd.Timestamp(r['after'])<pd.Timestamp(r['deadline'])
    sealed=json.loads(orderfile.read_bytes());rebuilt,_,source=books(day);assert rebuilt==sealed and source==r['source_hashes']
    with sqlite3.connect(LEDGER.as_uri()+'?mode=ro',uri=True) as db:
        x=db.execute('select r.payload,s.data,s.complete from rounds r join results s using(round_id) where r.round_id=? and r.state="accepted"',(r['round_id'],)).fetchone()
    if not x or not x[2]:return
    req,official=json.loads(x[0]),json.loads(x[1]);assert official['score']['pnl_complete'] and not official.get('voided_by')
    observed=auction.order_frame(official['orders']);assert auction.keys(observed)==auction.keys(auction.order_frame(req['orders']))
    variants={k:dict(tuple(auction.order_frame(v).groupby('delivery_utc'))) for k,v in sealed.items()}
    curves=pd.read_parquet(curve).groupby('delivery_utc');rows=[]
    for t,h in observed.groupby('delivery_utc'):
        px=h.day_ahead_price_eur_mwh.iloc[0];settle=h.realised_price_eur_mwh.iloc[0];fills=h.groupby('side').filled_mw.sum()
        mk=auction.normalize_prices(*curves.get_group(t)[auction.CURVES].to_numpy().T)
        residual,_=auction.validate_reinsertion(mk,auction.arrays(h),px,(fills.buy,fills.sell))
        for name,by in variants.items():
            v=by[t]
            if auction.keys(h)==auction.keys(v):
                rp=px;b=fills.buy;a=fills.sell;queue=0
            else:
                rp,(b,bu),(a,au)=auction.fill_bounds(residual,auction.arrays(v));queue=(bu-b+au-a)*abs(settle-rp)
            rows.append(dict(day=day,t=t,policy=name,pnl=(b-a)*(settle-rp),buy=b,sell=a,net=b-a,clearing=rp,settlement=settle,actual=h.pnl_eur.sum(),actual_q=fills.buy-fills.sell,queue_cash=queue))
    df=pd.DataFrame(rows);df['curve_sha256']=sha(curve);df['official_sha256']=hashlib.sha256(x[1].encode()).hexdigest()
    return df

def report(h,dest):
    """Report fixed six-day halves, adverse spreads, worst-day and leave-best-day results."""
    h=h.copy();native=h[h.policy.eq('native')].set_index('t')
    h['lift']=h.pnl-h.t.map(native.pnl);h['additional_mwh']=(h.net-h.t.map(native.net)).abs()
    h['stress5']=h.lift-5*h.additional_mwh;h['stress15']=h.lift-15*h.additional_mwh
    v5=h[h.policy.eq('v5')].set_index('t');h['v5_lift']=h.pnl-h.t.map(v5.pnl);h['v5_changed']=(h.net-h.t.map(v5.net)).abs()
    h['v5_stress5']=h.v5_lift-5*h.v5_changed;h['v5_stress15']=h.v5_lift-15*h.v5_changed
    h.to_parquet(dest/'hourly.parquet',index=False)
    d=h.groupby(['day','policy'])[['pnl','actual','lift','additional_mwh','stress5','stress15','v5_lift','v5_changed','v5_stress5','v5_stress15','queue_cash']].sum().reset_index()
    d.to_csv(dest/'daily.csv',index=False)
    rows=[]
    for split,z in [('all',d),('Dec29-Jan3',d[d.day<='2026-01-03']),('Jan4-Jan9',d[d.day>='2026-01-04'])]:
        for name,b in z.groupby('policy'):
            rows.append(dict(split=split,policy=name,days=len(b),cash=b.pnl.sum(),actual=b.actual.sum(),lift=b.lift.sum(),
                             versus_actual=(b.pnl-b.actual).sum(),versus_full_v5=b.pnl.sum()-z[z.policy.eq('v5')].pnl.sum(),changed=b.additional_mwh.sum(),
                             changed_against_v5=b.v5_changed.sum(),v5_stress5=b.v5_stress5.sum(),v5_stress15=b.v5_stress15.sum(),
                             stress5=b.stress5.sum(),stress15=b.stress15.sum(),worst=b.lift.min(),best=b.lift.max(),drop_best=b.lift.sum()-b.lift.max(),wins=(b.lift>0.01).sum(),queue_cash=b.queue_cash.sum()))
    pd.DataFrame(rows).to_csv(dest/'summary.csv',index=False)
    snaps={}
    for p in BOARD.glob('20??-??-??.json'):
        j=json.loads(p.read_bytes());u={v['team_name']:v['released_pnl_eur'] for v in j['entries']};u['third']=next(v['released_pnl_eur'] for v in j['entries'] if v['rank']==3);snaps[pd.Timestamp(j['as_of_simulated_at'])]=u
    cash=h.pivot(index='t',columns='policy',values='pnl')
    actual=h.drop_duplicates('t').set_index('t').actual
    peer=[]
    for end,now in sorted(snaps.items()):
        start=end-pd.Timedelta(days=1);hours=pd.date_range(start,periods=24,freq='h')
        if start not in snaps or not hours.isin(cash.index).all():continue
        diffs={k:now[k]-snaps[start][k] for k in TEAMS+['third']};assert abs(actual.loc[hours].sum()-diffs[TEAMS[0]])<=.2
        e=h[h.policy.eq('evening')].set_index('t').loc[hours];ew=e.pnl.sum();mwh=e.additional_mwh.sum()
        peer.append(dict(end=end,**diffs,**cash.loc[hours].sum().to_dict(),
                         evening_cash_after5=ew-5*mwh,evening_cash_after15=ew-15*mwh))
    pd.DataFrame(peer).to_csv(dest/'peers.csv',index=False)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('auction',type=Path);a.add_argument('--watch',action='store_true');args=a.parse_args()
    sys.path.insert(0,str(args.auction/'research/methods'));import score_wider_phase as auction
    dest=OUT/'grades';dest.mkdir(exist_ok=True,parents=True)
    while True:
        dates=[]
        for day in pd.date_range(FIRST,LAST):
            ds=str(day.date());out=dest/f'{ds}.parquet'
            if not out.exists():
                df=score(ds,auction)
                if df is not None:df.to_parquet(out,index=False)
            if out.exists():dates.append(pd.read_parquet(out))
        if dates:report(pd.concat(dates),dest)
        if len(dates)==12 or not args.watch:break
        time.sleep(8.)
