"""Evaluate selected probabilities, physical outcomes, actual cash and queue bounds on whole dates."""
import argparse,sys,json,sqlite3,time
from pathlib import Path
import numpy as np,pandas as pd
from sklearn.metrics import average_precision_score,brier_score_loss
from books import HERE,DATA,STATE,NATIVE,DEST,digest,bookset
from model import forecast_file

def one(day,z,auction,forward):
    ds=str(day.date());curve=DATA/f'curves-{ds}-{(day+pd.Timedelta(days=1)).date()}.parquet'
    if not curve.exists():return None
    if forward:
        rf=DEST/f'{ds}.json'
        if not rf.exists():return None
        r=json.loads(rf.read_bytes());f=DEST/f'{ds}.orders.json';pr=DEST/f'{ds}.pred.parquet';assert digest(f)==r['orders_sha256'] and digest(pr)==r['probabilities_sha256'] and digest(HERE/'model.pkl')==r['fit_sha256'] and digest(HERE/'design.json')==r['design_sha256']
        assert pd.Timestamp(r['after'])<pd.Timestamp(r['deadline']) and digest(DEST/f'{ds}.lags.parquet')==r['earlier_outcomes_sha256'] and digest(NATIVE/f'ladders-{ds}.json')==r['native_sha256']
        z=pd.read_parquet(pr);books={name:pd.DataFrame(x) for name,x in json.loads(f.read_bytes()).items()};check,_,_=bookset(ds,z)
        assert all(auction.keys(auction.order_frame(books[k]))==auction.keys(auction.order_frame(check[k])) for k in check)
    else:
        z=z[z.index.normalize().eq(day)] if hasattr(z.index.normalize(),'eq') else z[z.index.normalize()==day]
        books,r,_=bookset(ds,z)
    with sqlite3.connect(STATE.as_uri()+'?mode=ro',uri=True) as c:
        rec=c.execute('select r.payload,s.data,s.complete from rounds r join results s using(round_id) where r.round_id=? and r.state=\'accepted\'',(r['round_id'],)).fetchone()
    if not rec or not rec[2]:return None
    req,j=json.loads(rec[0]),json.loads(rec[1])
    if j.get('voided_by') or not j['score']['pnl_complete']:return None
    g=auction.order_frame(j['orders']);assert auction.keys(g)==auction.keys(auction.order_frame(req['orders']))
    allbooks={k:auction.order_frame(v) for k,v in books.items()};native=allbooks['native'];same=auction.keys(g)==auction.keys(native)
    split=lambda df:dict(tuple(df.groupby('delivery_utc')))
    gb=split(g);other={k:split(v) for k,v in allbooks.items()};levels=pd.read_parquet(curve).groupby('delivery_utc');rows=[]
    for t,fx in z.iterrows():
        h=gb[t];hi=h.groupby('side').filled_mw.sum();px=h.day_ahead_price_eur_mwh.iloc[0];settle=h.realised_price_eur_mwh.iloc[0];base=other['native'][t];residual=None;native_prices=base.price_eur_mwh.to_numpy();data={}
        for name,lookup in other.items():
            a=lookup[t];prices=a.price_eur_mwh.to_numpy();changed=int((prices!=native_prices).sum());cross=(a[a.side.eq('buy')].price_eur_mwh.max()>=a[a.side.eq('sell')].price_eur_mwh.min());ties=int(a[a.side.eq('buy')].price_eur_mwh.duplicated().sum());assert not cross and changed <= (1 if name=='nearest_morning' else 2)
            if changed==0 and same:cash=h.pnl_eur.sum();net=hi.buy-hi.sell;gross=hi.buy+hi.sell;qerror=0.
            else:
                if residual is None:
                    mk=auction.normalize_prices(*levels.get_group(t)[auction.CURVES].to_numpy().T);residual,_=auction.validate_reinsertion(mk,auction.arrays(h),px,(hi.buy,hi.sell))
                rp,(bl,bu),(sl,su)=auction.fill_bounds(residual,auction.arrays(a));cash=(bl-sl)*(settle-rp);net=bl-sl;gross=bl+sl;qerror=abs((bu-bl+su-sl)*(settle-rp))
            data[name]=(cash,net,gross)
            rows.append(dict(day=ds,t=t,model=name,pnl=cash,net=net,gross=gross,actual=h.pnl_eur.sum(),actual_q=hi.buy-hi.sell,changed=changed,ties=ties,cross=cross,tie_width=qerror,p=fx.p,base_p=fx.base_p,severity=fx.severity,base_severity=fx.base_severity,selected=fx.selected,residual=settle-(fx.da+fx.physical),spread=settle-px))
        assert data['tail'][1]-data['native'][1] <= 12.003
    return pd.DataFrame(rows)

def report(data,dest):
    dest.mkdir(exist_ok=True);data.to_parquet(dest/'hourly.parquet',index=False)
    f=data[data.model.eq('native')].set_index('t');base=data[data.model.eq('native')].set_index('t');z=data.copy();z['lift']=z.pnl-z.t.map(base.pnl);z['changed_mwh']=(z.net-z.t.map(base.net)).abs();z['feedback']=z.pnl-.0187*z.net*(z.net-z.actual_q);z['relative_stress']=z.lift-5*z.changed_mwh
    z['gross_stress']=z.pnl-5*z.gross;z['relative_gross_stress']=z.gross_stress-z.t.map(base.pnl-5*base.gross)
    periods={'all':z}
    if z.day.min()<'2025-12-01':periods.update(Oct1_25=z[z.day<='2025-10-25'],Oct26_Nov20=z[z.day>'2025-10-25'])
    cash=[];scores=[]
    for period,block in periods.items():
        if block.empty:continue
        nat=block[block.model.eq('native')];y=nat.residual.gt(40);g=nat[nat.selected]
        score=dict(period=period,n=len(nat),observed=y.mean(),mean_p=nat.p.mean(),base_mean=nat.base_p.mean(),brier=brier_score_loss(y,nat.p),base_brier=brier_score_loss(y,nat.base_p),ap=average_precision_score(y,nat.p),base_ap=average_precision_score(y,nat.base_p),selected=len(g),select_pred=g.p.mean(),select_event=g.residual.gt(40).mean(),select_residual=g.residual.mean(),severity_mae=(nat.loc[y,'severity']-(nat.loc[y,'residual']-40)).abs().mean(),base_severity_mae=(nat.loc[y,'base_severity']-(nat.loc[y,'residual']-40)).abs().mean());scores.append(score)
        for name,v in block.groupby('model'):
            daily=v.groupby('day').lift.sum();cash.append(dict(period=period,model=name,days=len(daily),cash=v.pnl.sum(),actual=v.actual.sum(),lift=v.lift.sum(),reverse_diff=v.pnl.sum()-block[block.model.eq('reverse')].pnl.sum(),gross=v.gross.sum(),changed_net=v.changed_mwh.sum(),wins=(daily>.01).sum(),loss=(daily<-.01).sum(),ex_best_two=daily.sum()-daily.nlargest(2).sum(),changed5=v.relative_stress.sum(),gross5=v.gross_stress.sum(),relative_gross5=v.relative_gross_stress.sum(),worst_relative=daily.min(),changed_rows=v.changed.sum(),marginal_tie=v.tie_width.sum(),same_price_buy=v.ties.sum(),crosses=v.cross.sum()))
    pd.DataFrame(cash).to_csv(dest/'cash.csv',index=False);pd.DataFrame(scores).to_csv(dest/'calibration.csv',index=False)
    z.groupby(['day','model'])[['pnl','actual','lift','changed_mwh','relative_stress','gross_stress']].sum().to_csv(dest/'daily.csv')
    print(pd.DataFrame(cash)[['period','model','cash','lift','reverse_diff','changed5','ex_best_two','same_price_buy']].round().to_string(index=False),flush=True)
def collect(start,end,forward,dest,auction):
    pred=None if forward else pd.read_parquet(HERE/'probabilities.parquet');parts=[];dest.mkdir(exist_ok=True,parents=True)
    for day in pd.date_range(start,end,tz='UTC'):
        ds=str(day.date());p=dest/f'{ds}.parquet'
        if not p.exists():
            s=one(day,pred,auction,forward)
            if s is None:continue
            s.to_parquet(p,index=False)
        parts.append(pd.read_parquet(p))
    if parts:report(pd.concat(parts,ignore_index=True),dest)
    return len(parts)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('auction',type=Path);a.add_argument('--forward',action='store_true');a.add_argument('--watch',action='store_true');args=a.parse_args()
    sys.path.insert(0,str(args.auction/'research/methods'));import score_wider_phase as auc
    first,last,where=('2025-12-10','2025-12-21',DEST/'grades') if args.forward else ('2025-10-01','2025-11-20',DATA/'upside-tail-offline')
    while True:
        n=collect(first,last,args.forward,where,auc)
        if not args.watch or n==12:break
        time.sleep(10)
