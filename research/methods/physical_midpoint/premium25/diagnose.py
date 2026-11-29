"""Separate sign accuracy from realised cash and reconcile portfolios with actual noon-to-noon releases."""
import json
from pathlib import Path
import numpy as np,pandas as pd
BOARD=Path('/private/tmp/sfh-top3-board')
NAMES=['2Good2BeTrue','aLLMighty aLLMonds','gex','Els Quantre Fantàstics']

def diagnose(h,dest,forward):
    """Compare original, pure-physical and their 25% blend on verified native heads only."""
    x=h[h.book.eq('premium') & h.verified].copy()
    x['blend']=.75*x.native_spread+.25*x.physical
    x['opposite']=1.25*x.native_spread-.25*x.physical
    same=x.native_spread*x.physical>0
    windows={'all':x}
    if forward:windows.update(first6=x[x.day<='2026-01-25'],last6=x[x.day>'2026-01-25'])
    else:windows.update({k:z for k,z in x.groupby(x.day.str[:7])})
    stats=[]
    for period,z in windows.items():
        for label,b in [('all',z),('agree',z[z.native_spread*z.physical>=0]),('disagree',z[z.native_spread*z.physical<0])]:
            if b.empty:continue
            obs=b.official_spread;native_correct=np.sign(b.native_spread)==np.sign(obs)
            for field in ['native_spread','blend','physical','opposite']:
                p=b[field];correct=np.sign(p)==np.sign(obs)
                stats.append(dict(period=period,heads=label,forecast=field,hours=len(b),mean_forecast=p.mean(),mean_spread=obs.mean(),mae=(p-obs).abs().mean(),sign_accuracy=correct.mean(),wrong_to_right=(correct&~native_correct).sum(),right_to_wrong=(~correct&native_correct).sum(),premium_lift_native=b.lift_native.sum(),premium_stress5_native=b.stress5_native.sum(),premium_lift_quantile=b.lift_q25.sum()))
    pd.DataFrame(stats).to_csv(dest/'signs.csv',index=False)
    snap={}
    for p in BOARD.glob('20??-??-??.json'):
        j=json.loads(p.read_bytes());v={e['team_name']:e['released_pnl_eur'] for e in j['entries']};v['third']=next(e['released_pnl_eur'] for e in j['entries'] if e['rank']==3);snap[pd.Timestamp(j['as_of_simulated_at'])]=v
    cash=h.pivot(index='t',columns='book',values='cash');actual=h.drop_duplicates('t').set_index('t').actual;pr=h[h.book.eq('premium')].set_index('t')
    rows=[]
    for end,next_scores in sorted(snap.items()):
        start=end-pd.Timedelta(days=1);idx=pd.date_range(start,periods=24,freq='h')
        if start not in snap or not idx.isin(cash.index).all():continue
        diffs={k:next_scores[k]-snap[start][k] for k in NAMES+['third']};assert abs(actual.loc[idx].sum()-diffs[NAMES[0]])<=.2
        rows.append(dict(end=end,**diffs,**cash.loc[idx].sum().to_dict(),premium_stress5=pr.loc[idx].stress5_native.sum()+cash.loc[idx].native.sum()))
    pd.DataFrame(rows).to_csv(dest/'peers.csv',index=False)
if __name__=='__main__':
    import argparse
    a=argparse.ArgumentParser();a.add_argument('path',type=Path);a.add_argument('--forward',action='store_true');arg=a.parse_args();diagnose(pd.read_parquet(arg.path/'hourly.parquet'),arg.path,arg.forward)
