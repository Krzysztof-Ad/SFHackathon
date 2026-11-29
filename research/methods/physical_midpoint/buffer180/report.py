"""Summarize independently re-cleared shape/size P&L across chronological windows and feedback stresses."""
from pathlib import Path
import numpy as np,pandas as pd
ROOT=Path('/private/tmp/sfh-thermal-gate/buffer180-fixed')
def summarize(mode):
    fs=sorted((ROOT/mode).glob('*.csv'))
    z=pd.concat([pd.read_csv(f) for f in fs],ignore_index=True);z=z[z.hours.eq(24)].copy()
    if z.empty:return
    natural=z[(z.buffer==4.5)&(z.span==30.5)&(z.power==1.35)&(z.weights=='equal')].set_index(['day','cap'])
    ix=pd.MultiIndex.from_frame(z[['day','cap']])
    for field in ['cash','fb1','fb2','mwh']:
        z['delta_'+field]=z[field]-natural[field].reindex(ix).to_numpy()
    z['extra5']=z.delta_fb1-5*z.changed_mwh
    windows={'all':z}
    if mode=='live':
        windows.update(aug_sep=z[z.day<'2025-10-01'],oct_nov=z[z.day.between('2025-10-01','2025-11-30')],dec=z[z.day.str.startswith('2025-12')],jan=z[z.day.str.startswith('2026-01')])
    else:
        windows.update({str(k):v for k,v in z.groupby(pd.to_datetime(z.day).dt.to_period('Q'))})
    rows=[]
    for period,d in windows.items():
        for cfg,b in d.groupby(['cap','buffer','span','power','weights']):
            w=np.r_[0,b.fb1.cumsum()];rows.append(dict(period=period,cap=cfg[0],buffer=cfg[1],span=cfg[2],power=cfg[3],weights=cfg[4],days=len(b),hours=b.hours.sum(),mean_daily_cash=b.fb1.mean(),worst=b.fb1.min(),drawdown=(np.maximum.accumulate(w)-w).max(),best_lift=b.delta_fb1.max(),worst_lift=b.delta_fb1.min(),drop_best=b.delta_fb1.sum()-b.delta_fb1.max(),wins=(b.delta_fb1>.01).sum(),**b[['cash','fb1','fb2','mwh','delta_cash','delta_fb1','delta_fb2','delta_mwh','extra5','queue_eur']].sum().to_dict()))
    s=pd.DataFrame(rows);s.to_csv(ROOT/f'{mode}-summary.csv',index=False)
    z.to_parquet(ROOT/f'{mode}-daily.parquet',index=False)
    return s
if __name__=='__main__':
    import sys
    for mode in sys.argv[1:]:
        s=summarize(mode)
        if s is not None:
            for k,v in s[s.period.eq('all')].groupby('cap'):
                print(mode,k);print(v.nlargest(3,'fb1')[['days','buffer','span','power','weights','delta_fb1','extra5','fb1','mwh']].round(2).to_string(index=False))
