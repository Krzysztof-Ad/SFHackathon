"""Build a bounded 6 MW one-sided physical correction and its prespecified controls from original source books."""
from pathlib import Path
import hashlib,json,os,sqlite3,time
import numpy as np,pandas as pd
from sfhackathon import connect
HERE=Path(__file__).resolve().parent;DATA=Path(os.environ.get('SFH_THERMAL_DATA','/private/tmp/sfh-thermal-gate'));SRC=DATA/'v5/forward';OUT=DATA/'selective-short6';OUT.mkdir(exist_ok=True)
NATIVE=Path.home()/'.local/state/sfhackathon/research/auction-allocation-20261128/phase3-paper'
STATE=Path.home()/'.local/state/sfhackathon/live';DB=STATE/'ledger.sqlite3'
FIRST='2026-03-19';LAST='2026-03-30';REG=HERE/'registration.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def original(day,r):
    """Resolve a matching native book from the early paper snapshot or accepted native/shadow."""
    f=NATIVE/f'ladders-{day}.json';deadline=pd.Timestamp(r['deadline'])
    if f.exists():
        n=json.loads(f.read_bytes());assert n['round_id']==r['round_id'] and pd.Timestamp(n['server_verified_at'])<deadline
        return n['full_v3'],sha(f),'native paper'
    with sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True) as c:
        row=c.execute('select r.payload,r.evidence,t.trial_id from rounds r left join trial_rounds t using(round_id) where r.round_id=? and r.state="accepted"',(r['round_id'],)).fetchone()
    if not row:raise FileNotFoundError('native')
    payload,proof,trial=row;assert pd.Timestamp(json.loads(proof)['accepted_at'])<deadline
    if trial:
        p=STATE/'trials'/trial/(r['round_id']+'.json');a=json.loads(p.read_bytes());assert pd.Timestamp(a['captured'])<pd.Timestamp(json.loads(proof)['accepted_at'])
        return a['full_v3'],sha(p),'trial shadow'
    return json.loads(payload)['orders'],hashlib.sha256(payload.encode()).hexdigest(),'accepted native'
def generate(day):
    """Create the five exact hourly books and return the gate decisions and original V5 receipt."""
    rf=SRC/f'{day}.json';r=json.loads(rf.read_bytes());native,nsha,source=original(day,r);pred=SRC/f'forecast-{day}.parquet';full=SRC/f'orders-no-trail-{day}.parquet'
    assert pd.Timestamp(r['server_after_book']) < pd.Timestamp(r['deadline'])
    assert sha(pred)==r['forecast_sha256'] and sha(full)==r['no_trail_sha256']
    n=pd.DataFrame(native);n['t']=pd.to_datetime(n.delivery_utc,utc=True)
    if len(n)!=480 or not n.volume_mw.eq(6).all():raise ValueError('not a native 60MW book')
    x=pd.read_parquet(pred);p=pd.read_parquet(full)
    out={};moves=[]
    for t,h in n.groupby('t'):
        b=np.sort(h[h.side.eq('buy')].price_eur_mwh.to_numpy())[::-1];a=np.sort(h[h.side.eq('sell')].price_eur_mwh.to_numpy());assert len(b)==len(a)==10
        da=x.da[t];sp=x.physical_spread[t];net=6*((b>=da).sum()-(a<=da).sum());nx=np.full(10,6.);f=p.loc[t]
        s=bool(sp< -15 and net>= -6);l=bool(sp>15 and net<=6);fair=da+sp
        ms=round(max(0.,min(5.,a[0]-(fair+5),a[0]-(b[0]+.0001))),4) if s else 0.
        ml=round(max(0.,min(5.,fair-5-b[0],a[0]-.0001-b[0])),4) if l else 0.
        sa=a.copy();sa[0]=round(a[0]-ms,4);ra=a.copy();ra[0]=min(r['order_constraints']['price_cap_eur_mwh'],round(a[0]+ms,4));lb=b.copy();lb[0]=round(b[0]+ml,4)
        assert b[0]<sa.min() and lb.max()<a[0]
        out[t]=dict(native=(b,a,nx,nx),short=(b,sa,nx,nx),long=(lb,a,nx,nx),reverse=(b,ra,nx,nx),v5=(f.buy.to_numpy(),f.sell.to_numpy(),f.mw.to_numpy(),f.mw.to_numpy()))
        moves.append(dict(t=str(t),physical=sp,da=da,expected_native_net=int(net),short=s,long=l,short_shift=ms,long_shift=ml))
    return out,moves,r,dict(native_source=source,native_sha=nsha,v5_receipt_sha=sha(rf),forecast_sha=sha(pred),full_v5_sha=sha(full))
def capture():
    """Seal the native references, all deterministic changes and source hashes during each registered open gate."""
    with connect(timeout=2,max_retries=0) as c:
        while not (OUT/f'{LAST}.json').exists():
            day=max(SRC.glob('20??-??-??.json')).stem
            if FIRST<=day<=LAST and not (OUT/f'{day}.json').exists():
                try:
                    books,moves,r,sources=generate(day);deadline=pd.Timestamp(r['deadline'])
                    if pd.Timestamp.now(tz='UTC')<deadline:
                        s=c.get_game_status();assert str(s['current_round']['id'])==r['round_id'] and s['current_round']['state']=='open'
                        of=OUT/f'{day}.orders.json';of.write_text(json.dumps({str(t):{k:[a.tolist() for a in v] for k,v in z.items()} for t,z in books.items()},separators=(',',':')))
                        u=c.get_game_status();assert str(u['current_round']['id'])==r['round_id'] and u['current_round']['state']=='open' and pd.Timestamp(u['server_time'])<deadline
                        proof=dict(day=day,round=r['round_id'],opened_check=s['server_time'],server_time=u['server_time'],deadline=r['deadline'],registration_sha=sha(REG),orders_sha=sha(of),moves=moves,**sources)
                        (OUT/f'{day}.json').write_text(json.dumps(proof,default=str,indent=2));print(day,sum(x['short'] for x in moves),sum(x['long'] for x in moves),flush=True)
                except Exception as e:print(day,type(e).__name__,str(e)[:100],flush=True)
            time.sleep(.4)
if __name__=='__main__':capture()
