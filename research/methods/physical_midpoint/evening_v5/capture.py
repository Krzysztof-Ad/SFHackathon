"""Precommit original V3, original untrailed V5 and the evening-only splice before gate close."""
from pathlib import Path
import hashlib,json,time
import pandas as pd
from sfhackathon import connect
BASE=Path('/private/tmp/sfh-thermal-gate')
SRC=BASE/'v5/forward'
NATIVE=Path.home()/'.local/state/sfhackathon/research/auction-allocation-20261128/phase3-paper'
HERE=Path(__file__).resolve().parent
OUT=BASE/'evening-original-v5'
FIRST='2025-12-29'
LAST='2026-01-09'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def books(day):
    native=NATIVE/f'ladders-{day}.json'
    receipt=SRC/f'{day}.json'
    v5=SRC/f'orders-no-trail-{day}.parquet'
    n=json.loads(native.read_bytes());r=json.loads(receipt.read_bytes())
    assert n['round_id']==r['round_id'] and n['game_id']==r['game_id'] and pd.Timestamp(n['logged_deadline'])==pd.Timestamp(r['deadline'])
    assert sha(v5)==r['no_trail_sha256']
    curves=pd.read_parquet(v5)
    phy=[dict(delivery_utc=t.isoformat(),side=side,price_eur_mwh=float(row[side]),volume_mw=float(row.mw)) for (t,_),row in curves.iterrows() for side in ['buy','sell']]
    v3=n['full_v3']; evening=lambda o:18<=int(o['delivery_utc'][11:13])<=23
    mix=[o for o in v3 if not evening(o)]+[o for o in phy if evening(o)]
    choices=dict(native=v3,v5=phy,evening=mix)
    caps=r['order_constraints']
    for b in choices.values():
        q=pd.DataFrame(b);s=q.groupby(['delivery_utc','side']);assert len(q)==480 and len(s)==48 and s.size().eq(10).all() and s.volume_mw.sum().sub(60).abs().max()<1e-6 and q.volume_mw.gt(0).all()
        assert q.price_eur_mwh.between(caps['price_floor_eur_mwh'],caps['price_cap_eur_mwh']).all()
    return choices,r,dict(native=sha(native),physical_receipt=sha(receipt),physical_orders=sha(v5))
def run():
    OUT.mkdir(exist_ok=True)
    with connect(timeout=3,max_retries=0) as client:
        if not (HERE/'registration.json').exists():
            s=client.get_game_status();r=s['current_round']
            (HERE/'registration.json').write_text(json.dumps(dict(first=FIRST,last=LAST,policy='Original uncapped untrailed V5 limits and tapered MW 18–23 UTC, original V3 everywhere else',controls=['native V3','full untrailed V5'],stress_eur_changed_mwh=[5,15],splits=['Dec29–Jan3','Jan4–9'],claims='12 full delivery days, up to 11 complete common noon-to-noon peer windows; worst daily lift and remove best day',registered_server_time=s['server_time'],registration_round=r['id'],delivery=r['delivery_day'],code_sha256=sha(Path(__file__))),default=str,indent=2))
        while not (OUT/f'{LAST}.json').exists():
            day=max(SRC.glob('20??-??-??.json')).stem
            if FIRST<=day<=LAST and not (OUT/f'{day}.json').exists():
                try:
                    chosen,r,h=books(day);s=client.get_game_status()
                    assert str(s['current_round']['id'])==r['round_id'] and s['current_round']['state']=='open'
                    of=OUT/f'{day}.orders.json';of.write_text(json.dumps(chosen,allow_nan=False,separators=(',',':')))
                    u=client.get_game_status();assert str(u['current_round']['id'])==r['round_id'] and u['current_round']['state']=='open' and pd.Timestamp(u['server_time'])<pd.Timestamp(r['deadline'])
                    rec=dict(day=day,round_id=r['round_id'],before=s['server_time'],after=u['server_time'],deadline=r['deadline'],source_hashes=h,orders_sha256=sha(of),registration_sha256=sha(HERE/'registration.json'))
                    (OUT/f'{day}.json').write_text(json.dumps(rec,default=str,indent=2));print(day,rec['after'],flush=True)
                except Exception as e:print(day,type(e).__name__,str(e)[:120],flush=True)
            time.sleep(.5)
if __name__=='__main__':run()
