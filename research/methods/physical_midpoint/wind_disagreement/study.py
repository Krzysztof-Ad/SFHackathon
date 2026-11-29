"""Test wind downside disagreement and a reversible one-rung fair-limited buy adjustment."""
from pathlib import Path
import hashlib,json,sqlite3,sys
import numpy as np,pandas as pd
HERE=Path(__file__).resolve().parent
DATA=Path('/private/tmp/sfh-thermal-gate')
STATE=Path.home()/'.local/state/sfhackathon/live/ledger.sqlite3'
NATIVE=Path.home()/'.local/state/sfhackathon/research/auction-allocation-20261128/phase3-paper'
WEIGHTS=np.array([.665,.212,.053,.070])
PROVIDERS=[f'wind_forecaster_{i}' for i in range(1,5)]

def gate(ds):
    """Compute candidate hours and a fair-limited price without any current-day outcomes."""
    day=pd.Timestamp(ds,tz='UTC');grid=pd.date_range(day,periods=24,freq='h')
    gatefile=DATA/'gate-inputs'/f'hourly-{ds}.parquet';view=pd.read_parquet(gatefile,columns=PROVIDERS+['wind_installed_mw','rev_wind_1_9']).reindex(grid)
    fpath=DATA/'v5/forward'/f'forecast-{ds}.parquet';p=json.loads((fpath.parent/f'{ds}.json').read_bytes());v5=pd.read_parquet(fpath).loc[grid]
    npath=NATIVE/f'ladders-{ds}.json';n=json.loads(npath.read_bytes())
    if (hashlib.sha256(fpath.read_bytes()).hexdigest()!=p['forecast_sha256'] or p['round_id']!=n['round_id'] or pd.Timestamp(p['server_after_book'])>=pd.Timestamp(p['deadline']) or pd.Timestamp(n['server_verified_at'])>=pd.Timestamp(p['deadline'])):raise ValueError('Mismatch in open-round sources')
    book=pd.DataFrame(n['full_v3']);book['delivery_utc']=pd.to_datetime(book.delivery_utc,utc=True);assert len(book)==480 and book.volume_mw.eq(6.).all()
    wx=view[PROVIDERS];weighted=wx@WEIGHTS;gap=(weighted-wx.min(axis=1))/view.wind_installed_mw
    selected=gap.rank(method='first',ascending=False).le(3)&view.rev_wind_1_9.lt(0)&v5.physical_spread.gt(0)&wx.notna().all(axis=1)
    if len(gap.dropna())<24:selected[:]=False
    info=pd.DataFrame(dict(wind_da=weighted,wind_gap=gap,wind_rev=view.rev_wind_1_9,sp=v5.physical_spread,da=v5.da,gate=selected),index=grid)
    return info,book,p

def study(a, selection=gate, out=HERE):
    rows=[];hashes=[]
    with sqlite3.connect(STATE.as_uri()+'?mode=ro',uri=True) as db:
        weather=pd.read_sql("select delivery_utc,wind_mw from live_market where delivery_day>='2025-07-31' and delivery_day<='2025-11-20'",db)
        weather.index=pd.to_datetime(weather.delivery_utc,utc=True)
        for day in pd.date_range('2025-07-31','2025-11-20',tz='UTC'):
            ds=str(day.date());fx,b,r=selection(ds)
            curve=DATA/f'curves-{ds}-{(day+pd.Timedelta(days=1)).date()}.parquet'
            raw=db.execute("select r.payload,s.data from rounds r join results s using(round_id) where r.round_id=? and r.state='accepted' and s.complete=1",(r['round_id'],)).fetchone()
            if not curve.exists() or not raw:continue
            req,result=map(json.loads,raw)
            if result.get('voided_by') or not result['score']['pnl_complete']:continue
            g=a.order_frame(result['orders']);assert a.keys(a.order_frame(req['orders']))==a.keys(g);same=a.keys(g)==a.keys(b)
            cg=pd.read_parquet(curve).groupby('delivery_utc');gb=dict(tuple(g.groupby('delivery_utc')));native=dict(tuple(b.groupby('delivery_utc')))
            for t,x in fx.iterrows():
                group=gb[t];ng=native[t];bid,ask,bv,sv=a.arrays(ng);i=bid.argmax();floor=r['order_constraints']['price_floor_eur_mwh'];cap=r['order_constraints']['price_cap_eur_mwh'];step=round(max(0.,min(5.,x.da+x.sp-bid[i],ask.min()-.0001-bid[i],cap-bid[i])),4) if x.gate else 0.
                fi=group.groupby('side').filled_mw.sum();px=group.day_ahead_price_eur_mwh.iloc[0];st=group.realised_price_eur_mwh.iloc[0]
                lam=(st-px);basecash=group.pnl_eur.sum();basebuy=fi.buy;basesell=fi.sell
                if step or not same:
                    market=a.normalize_prices(*cg.get_group(t)[a.CURVES].to_numpy().T);rem,_=a.validate_reinsertion(market,a.arrays(group),px,(fi.buy,fi.sell))
                def value(delta):
                    if same and delta==0:return basecash,fi.buy,fi.sell,0.
                    edit=bid.copy();edit[i]=min(cap,max(floor,np.round(edit[i]+delta,4)))
                    rp,(bl,bu),(sl,su)=a.fill_bounds(rem,(edit,ask,bv,sv));spread=st-rp
                    return (bl-sl)*spread,bl,sl,abs((bu-bl+su-sl)*spread)
                n,nb,ns,ni=value(0.);up,ub,us,ui=value(step);dn,dbu,dse,di=value(-step)
                rows.append(dict(day=ds,utc=t,spread=lam,predicted=x.sp,wind_delta=weather.loc[t,'wind_mw']-x.wind_da,gate=bool(x.gate),step=step,weighted_wind=x.wind_da,wind_gap=x.wind_gap,rev=x.wind_rev,
                                 early_residual=x.get('early_residual',np.nan),actual=basecash,native=n,up=up,down=dn,native_net=nb-ns,up_net=ub-us,down_net=dbu-dse,native_mwh=nb+ns,up_mwh=ub+us,down_mwh=dbu+dse,queue_width=max(ni,ui,di)))
            hashes.append(dict(day=ds,round=r['round_id'],forecast=r['forecast_sha256'],native_sha256=hashlib.sha256((NATIVE/f'ladders-{ds}.json').read_bytes()).hexdigest(),curve_sha256=hashlib.sha256(curve.read_bytes()).hexdigest()))
    z=pd.DataFrame(rows);z['hi']=z.groupby('day').spread.transform('mean')>40;z['active']=z.step.gt(0);z['lift']=z.up-z.native;z['extra_net']=(z.up_net-z.native_net).abs();z['vs_reverse']=z.up-z.down;z['period']=np.select([z.day<'2025-09-01',z.day<'2025-10-01',z.day<'2025-11-01'],['Jul31-Aug','Sep','Oct'],default='Nov1-20')
    out.mkdir(exist_ok=True,parents=True);z.to_parquet(out/'hourly.parquet',index=False);pd.DataFrame(hashes).to_csv(out/'hashes.csv',index=False)
    for period,v in [('all',z),*z.groupby('period')]:
        cash=v.groupby('day')[['lift','vs_reverse','gate','active','extra_net']].sum()
        print(period,'days',len(cash),'active hrs',v.active.sum(),'changed fills',v.extra_net.gt(.001).sum(),'lift/direction/exbest2/changed5',round(v.lift.sum()),round(v.vs_reverse.sum()),round(v.lift.sum()-cash.lift.nlargest(2).sum()),round(v.lift.sum()-5*v.extra_net.sum()),'win/loss',sum(cash.lift>.01),sum(cash.lift<-.01),flush=True)
    print(z.groupby(['hi','gate']).agg(hours=('spread','size'),days=('day','nunique'),spread=('spread','mean'),forecast=('predicted','mean'),wind_error=('wind_delta','mean'),lift=('lift','sum')).round(2).to_string())
if __name__=='__main__':
    sys.path.insert(0,str(Path(sys.argv[1])/'research/methods'));import score_wider_phase as a
    study(a)
