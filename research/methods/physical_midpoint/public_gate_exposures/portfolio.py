"""Build one legal signed marketable row per hour and re-clear the five portfolios independently."""
import argparse,json,sqlite3,sys,hashlib
from pathlib import Path
import numpy as np,pandas as pd
from prepare import BLOCK,EXTRA,HERE,TEAM,STATE,load_gate,SOURCE

DATA=Path('/private/tmp/sfh-thermal-gate')
FORECAST=Path('/private/tmp/sfh-top3-board/gate-exposures')
PUBLIC=Path('/private/tmp/sfh-top3-board')
MODELS=TEAM+['top_three_median']

def signed(q):
    """Round a model position to four decimal MW before order construction."""
    return round(float(q),4)

def forecasts(day,archived=False):
    features,receipt=load_gate(day)
    if archived:
        path=FORECAST/f'{day}.csv';info=json.loads((FORECAST/f'{day}.json').read_bytes())
        if info['source']!=receipt['forecast_sha256'] or info['round_id']!=receipt['round_id'] or hashlib.sha256(path.read_bytes()).hexdigest()!=info['prediction_sha256'] or pd.Timestamp(info['after'])>=pd.Timestamp(info['deadline']):
            raise ValueError('Exposure receipt verification failed')
        q=pd.read_csv(path,index_col=0);q.index=pd.to_datetime(q.index,utc=True)
    else:
        coef=pd.read_csv(HERE/'coefficients.csv');coef=coef[coef.model.eq('features')].set_index('team')
        q=features[BLOCK+EXTRA]@coef[BLOCK+EXTRA].T
    q['top_three_median']=q[TEAM[:3]].median(axis=1)
    return q.map(signed), receipt

def orders(q,limits):
    """Map signed estimates to single legal hourly buy/sell rows at the corresponding brief bounds."""
    if q.gt(limits['max_buy_mw_per_product']).any() or (-q).gt(limits['max_sell_mw_per_product']).any() or limits['max_orders_per_side_per_product']<1:
        raise ValueError('Model portfolio exceeds round limits')
    return [dict(delivery_utc=str(t),side='buy' if v>0 else 'sell',volume_mw=abs(v),price_eur_mwh=limits['price_cap_eur_mwh'] if v>0 else limits['price_floor_eur_mwh']) for t,v in q.items() if v]

def one(ds,auction,archive,require_order_proof=False,hybrid=False):
    day=pd.Timestamp(ds,tz='UTC');q,receipt=forecasts(ds,archive)
    curve=DATA/f'curves-{ds}-{(day+pd.Timedelta(days=1)).date()}.parquet'
    if not curve.exists():curve=PUBLIC/'curves'/curve.name
    if not curve.exists():return None
    with sqlite3.connect(STATE.as_uri()+'?mode=ro',uri=True) as db:
        rec=db.execute('select r.payload,s.data,s.complete from rounds r join results s using(round_id) where r.round_id=?',(receipt['round_id'],)).fetchone()
    if not rec:return None
    official_file=PUBLIC/'curves'/f'outcome-{ds}.json'
    if rec[2]:r=json.loads(rec[1])
    elif official_file.exists():r=json.loads(official_file.read_bytes())
    else:return None
    req=json.loads(rec[0]);assert r['round_id']==receipt['round_id']
    if r.get('voided_by'):return None
    actual=auction.order_frame(r['orders']);assert auction.keys(actual)==auction.keys(auction.order_frame(req['orders']))
    ok=actual.groupby('delivery_utc').pnl_available.transform('all')
    actual=actual[ok];assert actual.pnl_eur.notna().all()
    curves=pd.read_parquet(curve).groupby('delivery_utc')
    bounds=receipt['order_constraints'];policies={k:orders(q[k],bounds) for k in MODELS}
    if require_order_proof:
        pre=json.loads((FORECAST/'portfolios'/f'{ds}.json').read_bytes());raw=FORECAST/'portfolios'/f'{ds}.orders.json'
        assert pre['round_id']==receipt['round_id'] and hashlib.sha256(raw.read_bytes()).hexdigest()==pre['book_sha256'] and json.loads(raw.read_bytes())==policies
        assert pd.Timestamp(pre['server_time'])<pd.Timestamp(pre['deadline'])
    translated={}
    if hybrid:
        from hybrid import books,DEST as hybrid_dir,digest
        extra,_,native_hash,_=books(ds,archive)
        for name,ords in extra.items():
            translated[name]=dict(tuple(auction.order_frame(ords).groupby('delivery_utc')))
        if archive and (hybrid_dir/f'{ds}.json').exists():
            proof=json.loads((hybrid_dir/f'{ds}.json').read_bytes());raw=hybrid_dir/f'{ds}.orders.json'
            assert proof['native_sha256']==native_hash and proof['orders_sha256']==digest(raw) and json.loads(raw.read_bytes())==extra
            assert pd.Timestamp(proof['after'])<pd.Timestamp(proof['deadline']) and proof['round_id']==receipt['round_id']
    rows=[]
    for t,g in actual.groupby('delivery_utc'):
        market=auction.normalize_prices(*curves.get_group(t)[auction.CURVES].to_numpy().T)
        official=g.groupby('side').filled_mw.sum();px=g.day_ahead_price_eur_mwh.iloc[0];settle=g.realised_price_eur_mwh.iloc[0]
        stripped,_=auction.validate_reinsertion(market,auction.arrays(g),px,(official.buy,official.sell))
        for name in (list(translated) if hybrid else MODELS):
            if hybrid:
                block=translated[name][t];book=auction.arrays(block);v=np.nan
                if auction.keys(block)==auction.keys(g):
                    rows.append(dict(t=t,model=name,expected=v,net=official.buy-official.sell,gross=official.buy+official.sell,pnl=g.pnl_eur.sum(),lo=g.pnl_eur.sum(),hi=g.pnl_eur.sum(),mark=settle,own_actual=g.pnl_eur.sum(),official_price=px,reclear=px))
                    continue
            else:
                v=q.loc[t,name];bid=([bounds['price_cap_eur_mwh']],[v]) if v>0 else ([],[]);ask=([bounds['price_floor_eur_mwh']],[-v]) if v<0 else ([],[])
                book=tuple(map(np.asarray,(bid[0],ask[0],bid[1],ask[1])))
            rp,(bl,bu),(sl,su)=auction.fill_bounds(stripped,book);spread=settle-rp
            low,high=sorted(((bl-su)*spread,(bu-sl)*spread))
            rows.append(dict(t=t,model=name,expected=v,net=bl-sl,gross=bl+sl,pnl=(bl-sl)*spread,lo=low,hi=high,mark=settle,own_actual=g.pnl_eur.sum(),official_price=px,reclear=rp))
    return pd.DataFrame(rows) if rows else None


def captured_marks():
    standings={}
    for path in sorted(PUBLIC.glob('2025-??-??.json')):
        b=json.loads(path.read_bytes());t=pd.Timestamp(b['as_of_simulated_at']);standings[t]={v['team_name']:v['released_pnl_eur'] for v in b['entries']}
    return pd.DataFrame(standings).T.sort_index()


def score(start,end,auction,archived,dest,hybrid=False):
    rows=[]
    for dt in pd.date_range(start,end):
        ds=str(dt.date());whole=archived and (FORECAST/'portfolios'/f'{ds}.json').exists()
        if archived and not (FORECAST/f'{ds}.json').exists():continue
        f=one(ds,auction,archived,whole,hybrid)
        if f is not None:rows.append(f)
    if not rows:return
    z=pd.concat(rows);z['end']=(z.t-pd.Timedelta(hours=12)).dt.normalize()+pd.Timedelta(hours=36)
    if not archived:z=z[z.end.between(pd.Timestamp('2025-10-01T12Z'),pd.Timestamp('2025-10-16T12Z'))]
    counts=z.groupby('end').t.nunique();z=z[z.end.isin(counts[counts==24].index)]
    marks=captured_marks();peer=marks.diff();peer=peer[marks.index.to_series().diff().eq(pd.Timedelta(days=1))]
    z=z[z.end.isin(peer.index)];dest.mkdir(exist_ok=True,parents=True)
    if z.empty:return
    table=z.pivot_table(index='end',columns='model',values='pnl',aggfunc='sum')
    own=z.drop_duplicates('t').groupby('end').own_actual.sum();assert np.max(np.abs(own-peer.loc[own.index,TEAM[-1]]))<.2
    for n in TEAM:
        table['public_'+n]=peer.loc[table.index,n]
    table.to_csv(dest/'window-cash.csv');z.to_parquet(dest/'hourly.parquet',index=False)
    rows=[]
    for m in z.model.unique():
        v=z[z.model.eq(m)]
        rec=dict(model=m,n=len(table),cash=table[m].sum(),mwh=v.gross.sum(),worst=table[m].min(),fill_error=(v.net-v.expected).abs().max(),queue_width=(v.hi-v.lo).sum())
        for n in TEAM:
            diff=table[m]-table['public_'+n];rec['minus_'+n]=diff.sum();rec['wins_'+n]=(diff>.01).sum()
        rows.append(rec)
    out=pd.DataFrame(rows);out.to_csv(dest/'summary.csv',index=False);print('Reference public cash',table[[f'public_{k}' for k in TEAM]].sum().round().to_dict());print(out.round().to_string(index=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('auction_source',type=Path);p.add_argument('start');p.add_argument('end');p.add_argument('dest',type=Path);p.add_argument('--archived',action='store_true');p.add_argument('--hybrid',action='store_true');a=p.parse_args()
    sys.path.insert(0,str(a.auction_source/'research/methods'));import score_wider_phase as auc
    score(a.start,a.end,auc,a.archived,a.dest,a.hybrid)
