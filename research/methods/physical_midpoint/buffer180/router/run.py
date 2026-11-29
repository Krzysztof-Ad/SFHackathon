"""Fit a predeclared embargoed logistic router, seal future probabilities and re-clear actual soft books."""
import argparse,json,hashlib,sqlite3,sys,time
from pathlib import Path
import numpy as np,pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sfhackathon import connect
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));import replay as engine
BASE=engine.ROOT;OUT=BASE/'router';OUT.mkdir(exist_ok=True);REG=HERE/'registration.json'
CAPS=[60,180];F=['lag1','lag3','lag7','trend','vol7'];cutoff=pd.Timestamp('2026-01-12')
def add_recent(last):
    """Backfill small daily counterfactual labels from originally sealed native books and published curves."""
    for d in pd.date_range('2026-01-13',last):
        ds=str(d.date());f=BASE/'live'/f'{ds}.csv'
        if not f.exists():
            x=engine.live(ds)
            if x is not None:engine.persist(ds,x,f.parent)
def market():
    archive=pd.read_parquet(engine.FROZEN);archive['day']=pd.to_datetime(archive.delivery_utc).dt.date
    a=archive.groupby('day').spread.agg(mean='mean',vol=lambda x:x.abs().mean());a.index=pd.to_datetime(a.index)
    with sqlite3.connect(engine.LEDGER.as_uri()+'?mode=ro',uri=True) as c:
        v=pd.read_sql('select delivery_day as day,avg(settlement-day_ahead) as mean,avg(abs(settlement-day_ahead)) as vol from live_market where realised_available=1 and voided_by is null and day_ahead is not null and settlement is not null group by delivery_day having count(*)=24',c,index_col='day')
    v.index=pd.to_datetime(v.index);return pd.concat([a,v])[lambda t:~t.index.duplicated(keep='last')].sort_index()
def panel(cap,end):
    """Attach predictors with an exact four-calendar-day embargo and seven contiguous preceding label days."""
    chunks=[pd.read_parquet(HERE.parent/f'{src}-daily.parquet',columns=['day','cap','buffer','span','weights','power','fb1']) for src in ['archive','live']]
    for f in sorted((BASE/'live').glob('2026-*.csv')):
        if cutoff<pd.Timestamp(f.stem)<=end:chunks.append(pd.read_csv(f,usecols=chunks[0].columns))
    b=pd.concat(chunks,ignore_index=True);b=b[(b.cap==cap)&(b.buffer==4.5)&(b.weights=='equal')&(b.power==1.35)&b.span.isin([14.,30.5])]
    b=b.pivot(index='day',columns='span',values='fb1');b.index=pd.to_datetime(b.index)
    b=b.reindex(pd.date_range('2024-01-01',end));b['edge']=b[14.]-b[30.5]
    e=b.edge.shift(4)/cap;m=market().reindex(b.index).shift(4)
    b['lag1']=e;b['lag3']=e.rolling(3).mean();b['lag7']=e.rolling(7).mean()
    b['trend']=m['mean'].rolling(3).mean()-m['mean'].shift(3).rolling(4).mean();b['vol7']=m.vol.rolling(7).mean()
    return b
def choose(b,d,prior):
    feat=b.loc[d,F];train=b.loc[:d-pd.Timedelta(days=4)].dropna(subset=F+['edge']).tail(120)
    if feat.isna().any() or len(train)<60 or train.edge.gt(0).nunique()<2:return 0.,False,False
    m=make_pipeline(StandardScaler(),LogisticRegression(C=.25,max_iter=120,random_state=0))
    m.fit(train[F],train.edge.gt(0));p=float(m.predict_proba(feat.to_frame().T)[0,1])
    return p,(p>=.55 or (prior and p>.45)),True
def routes(cap,end,only=None):
    b=panel(cap,end);prior=False;out=[]
    for d in pd.date_range(b.index.min(),end):
        if only is not None and d<only:continue
        if d not in b.index:continue
        if d<end and pd.isna(b.loc[d,'edge']):prior=False;continue
        p,hard,usable=choose(b,d,prior);prior=hard
        out.append(dict(day=str(d.date()),cap=cap,p=p,hard=hard,usable=usable,label=b.loc[d,'edge']))
    return pd.DataFrame(out)
def watch():
    store=OUT/'forward';store.mkdir(exist_ok=True);last=None
    with connect(timeout=3,max_retries=0) as c:
        while not (store/'2026-02-26.json').exists():
            files=sorted(engine.NATIVE.glob('ladders-20??-??-??.json'));nf=files[-1];ds=nf.stem[-10:]
            # Original native submission is an alternate gate source if the research ladder observer is late.
            with sqlite3.connect(engine.LEDGER.as_uri()+'?mode=ro',uri=True) as db:
                x=db.execute('select r.round_id,r.payload,r.evidence,t.trial_id from rounds r left join trial_rounds t using(round_id) where r.state="accepted" order by r.rowid desc limit 1').fetchone()
            if x and x[3] is None:
                req=json.loads(x[1]);new=req['orders'][0]['delivery_utc'][:10]
                if new>ds and '2026-02-15'<=new<='2026-02-26':
                    sub=OUT/'native';sub.mkdir(exist_ok=True);fallback=sub/f'ladders-{new}.json'
                    if not fallback.exists():
                        cur=c.get_game_status()['current_round']
                        if str(cur['id'])==x[0] and cur['state']=='open' and float(cur['order_limits']['max_buy_mw_per_product'])==60:
                            assert len(req['orders'])==480 and all(o['volume_mw']==6. for o in req['orders'])
                            nr=dict(round_id=x[0],full_v3=req['orders'],logged_deadline=cur['submission_deadline'],order_constraints=cur['order_limits'],accepted_at=json.loads(x[2])['accepted_at'])
                            fallback.write_text(json.dumps(nr,default=str,separators=(',',':')))
                    if fallback.exists():nf=fallback;ds=new
            if ds!=last and ds<'2026-02-15':
                add_recent(pd.Timestamp(ds)-pd.Timedelta(days=4));last=ds
            if '2026-02-15'<=ds<='2026-02-26' and not (store/f'{ds}.json').exists():
                n=json.loads(nf.read_bytes());deadline=pd.Timestamp(n['logged_deadline'])
                if pd.Timestamp.now(tz='UTC')<deadline-pd.Timedelta(seconds=.7):
                    d=pd.Timestamp(ds);add_recent(d-pd.Timedelta(days=4));choices=[]
                    for cap in CAPS:
                        b=panel(cap,d)
                        # Use the previous sealed choice for hysteresis; calculate the initial state from preceding published dates.
                        prev=store/f'{(d-pd.Timedelta(days=1)).date()}.json'
                        if prev.exists():prior=next(i['hard'] for i in json.loads(prev.read_bytes())['routes'] if i['cap']==cap)
                        else:
                            prior=False
                            for td in pd.date_range(d-pd.Timedelta(days=20),d-pd.Timedelta(days=1)):
                                _,prior,_=choose(b,td,prior)
                        p,hard,eligible=choose(b,d,prior);choices.append(dict(cap=cap,p=p,hard=bool(hard),usable=eligible))
                    q=c.get_game_status()
                    if str(q['current_round']['id'])==n['round_id'] and q['current_round']['state']=='open' and pd.Timestamp(q['server_time'])<deadline:
                        receipt=dict(day=ds,round=n['round_id'],server_time=q['server_time'],deadline=n['logged_deadline'],source_sha256=hashlib.sha256(nf.read_bytes()).hexdigest(),registration_sha256=hashlib.sha256(REG.read_bytes()).hexdigest(),routes=choices)
                        (store/f'{ds}.json').write_text(json.dumps(receipt,default=str,indent=2));print(ds,choices,flush=True)
            time.sleep(.35)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('action',choices=['routes','watch']);args=a.parse_args()
    if args.action=='watch':watch()
    else:
        e=pd.Timestamp('2026-01-12');pd.concat([routes(cap,e) for cap in CAPS]).to_csv(OUT/'historical-routes.csv',index=False)
