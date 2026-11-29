"""Score each complete noon release against named public teams and the contemporaneous third-place score."""
from pathlib import Path
import json
import numpy as np,pandas as pd
HERE=Path(__file__).resolve().parent
BOARD=Path('/private/tmp/sfh-top3-board')
NAMES=['2Good2BeTrue','aLLMighty aLLMonds','gex','Els Quantre Fantàstics']

def scores(hourly,dest):
    cash=hourly.pivot(index='t',columns='model',values='pnl')
    actual=hourly.drop_duplicates('t').set_index('t').actual
    snapshots={}
    for f in sorted(BOARD.glob('2025-??-??.json')):
        j=json.loads(f.read_bytes());t=pd.Timestamp(j['as_of_simulated_at']);v={e['team_name']:e['released_pnl_eur'] for e in j['entries']};v['third']=next(e['released_pnl_eur'] for e in j['entries'] if e['rank']==3);snapshots[t]=v
    rows=[]
    for end,v in sorted(snapshots.items()):
        start=end-pd.Timedelta(days=1)
        if start not in snapshots:continue
        idx=pd.date_range(start,periods=24,freq='h')
        if not idx.isin(cash.index).all():continue
        b={col:v[col]-snapshots[start][col] for col in NAMES+['third']}
        if abs(actual.loc[idx].sum()-b['2Good2BeTrue'])>.2:raise ValueError('Own cash differs from official release')
        r=dict(end=end,**{f'public_{k}':n for k,n in b.items()},**cash.loc[idx].sum().to_dict());rows.append(r)
    if rows:
        z=pd.DataFrame(rows).set_index('end');z.to_csv(dest);print('Peer windows',len(z),z.index.min(),z.index.max(),z.sum().round().to_dict())
if __name__=='__main__':
    import sys
    p=Path(sys.argv[1]);scores(pd.read_parquet(p/'hourly.parquet'),p/'peer-cash.csv')
