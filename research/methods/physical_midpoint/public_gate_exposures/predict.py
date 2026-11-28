"""Issue signed MW-equivalent estimates from the frozen calibration while the current gate is open."""
import hashlib,json,time
from pathlib import Path
import numpy as np,pandas as pd
from sfhackathon import connect
from prepare import BLOCK,EXTRA,HERE,SOURCE,TEAM,load_gate
from portfolio import MODELS,orders,signed
from sf_hackathon_client import APIError
DEST=Path('/private/tmp/sfh-top3-board/gate-exposures')

def once():
    published = max(SOURCE.glob('20??-??-??.json'), default=None)
    if published is None:return
    ds=published.stem
    DST=DEST/f'{ds}.json'
    if DST.exists():return
    hint=json.loads(published.read_bytes())
    if pd.Timestamp.now(tz='UTC')>=pd.Timestamp(hint['deadline']):return
    with connect(timeout=2,max_retries=0) as c:
        u=c.get_game_status();r=u['current_round']
        if str(r['delivery_day'])!=ds:return
        h,receipt=load_gate(ds);coef=pd.read_csv(HERE/'coefficients.csv');coef=coef[coef.model.eq('features')].set_index('team')
        if str(r['id'])!=receipt['round_id'] or r['state']!='open':return
        h=h[BLOCK+EXTRA]@coef[BLOCK+EXTRA].T
        DEST.mkdir(exist_ok=True);p=DEST/f'{ds}.csv'
        h.to_csv(p)
        book_dir=DEST/'portfolios';book_dir.mkdir(exist_ok=True)
        pos=h.copy();pos['top_three_median']=pos[TEAM[:3]].median(axis=1);pos=pos.map(signed)
        data={name:orders(pos[name],receipt['order_constraints']) for name in MODELS}
        book=book_dir/f'{ds}.orders.json';book.write_text(json.dumps(data,separators=(',',':'),allow_nan=False))
        v=c.get_game_status()
        if r['id']!=v['current_round']['id'] or v['current_round']['state']!='open' or v['server_time']>=r['submission_deadline']:return
        DST.write_text(json.dumps(dict(day=ds,round_id=str(r['id']),source=receipt['forecast_sha256'],coef_sha256=hashlib.sha256((HERE/'coefficients.csv').read_bytes()).hexdigest(),prediction_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),before=u['server_time'],after=v['server_time'],deadline=r['submission_deadline']),default=str,indent=2))
        (book_dir/f'{ds}.json').write_text(json.dumps(dict(day=ds,round_id=str(r['id']),design_sha256=hashlib.sha256((HERE/'portfolio-design.json').read_bytes()).hexdigest(),book_sha256=hashlib.sha256(book.read_bytes()).hexdigest(),server_time=v['server_time'],deadline=r['submission_deadline']),default=str,indent=2))
        print(ds,'label sensitivities',h.mean().round(1).to_dict(),flush=True)

if __name__=='__main__':
    import sys
    while True:
        try:once()
        except (FileNotFoundError, json.JSONDecodeError):pass
        except APIError as e:
            if e.status_code not in (None,409,429,502,503,504):raise
        if '--watch' not in sys.argv:break
        time.sleep(.7)
