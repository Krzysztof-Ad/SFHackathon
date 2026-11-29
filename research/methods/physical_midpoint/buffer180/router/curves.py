"""Read released missing curve days once from the official endpoint and archive existing native submissions."""
import sys,json,sqlite3,time
from pathlib import Path
import pandas as pd
from run import OUT,engine
sys.path.insert(0,str(Path(__file__).resolve().parents[2]));from grade_live_ladder import curve_file
def fetch(day):
    """Use a sealed private research native if present, otherwise the accepted original native audit."""
    dest=OUT/'curves';dest.mkdir(exist_ok=True)
    d=pd.Timestamp(day,tz='UTC');key=f'curves-{day}-{(d+pd.Timedelta(days=1)).date()}.parquet'
    with sqlite3.connect(engine.LEDGER.as_uri()+'?mode=ro',uri=True) as c:
        x=c.execute('select r.round_id,r.payload,r.evidence,t.trial_id,s.complete from rounds r left join trial_rounds t using(round_id) left join results s using(round_id) where r.state="accepted" and json_extract(r.payload,"$.orders[0].delivery_utc") like ? limit 1',(day+'%',)).fetchone()
    if not x or not x[4]:return False
    native=OUT/'native'/f'ladders-{day}.json';research=engine.NATIVE/native.name
    if not native.exists() and not research.exists() and not x[3]:
        req=json.loads(x[1])['orders'];assert len(req)==480 and all(o['volume_mw']==6 for o in req)
        native.parent.mkdir(exist_ok=True);native.write_text(json.dumps(dict(round_id=x[0],full_v3=req,order_constraints=dict(max_buy_mw_per_product=60),accepted_at=json.loads(x[2])['accepted_at']),separators=(',',':')))
    if (engine.DATA/key).exists() or (dest/key).exists():return True
    return curve_file(d,engine.DATA,dest,engine.auc) is not None
if __name__=='__main__':
    while True:
        done=0
        for d in pd.date_range('2026-02-17','2026-02-26').strftime('%Y-%m-%d'):
            try:done+=fetch(d)
            except Exception as e:print(d,type(e).__name__,str(e)[:100],flush=True)
        if done==10:break
        time.sleep(6.)
