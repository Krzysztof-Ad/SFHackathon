"""Summarize matched paper-return concentration, exposure, and fixed-settlement downside."""
import argparse
import numpy as np
import pandas as pd
from capture import HERE

def report(daytime=False):
    """Calculate full-window cash, daily drawdown and paired differences on settled products."""
    root=HERE/"daytime" if daytime else HERE
    models=("v3","physical","mid","daytime") if daytime else ("v3","physical","mid")
    f=pd.read_parquet(root/"hourly.parquet")
    daily=f.groupby("day")[[n+"_cash" for n in models]].sum()
    rows=[]
    for name in models:
        cash=f[name+"_cash"];filled=f[name+"_gross"]
        d=daily[name+"_cash"];eq=np.r_[0.,d.cumsum()]
        rows.append(dict(model=name,days=len(d),hours=len(f),eur=cash.sum(),gross_mwh=filled.sum(),
            buy_mwh=f[name+"_net"].clip(lower=0).sum(),sell_mwh=-f[name+"_net"].clip(upper=0).sum(),
            worst_day=d.min(),best_day=d.max(),drawdown=(np.maximum.accumulate(eq)-eq).max(),positive_days=(d>0).sum(),
            stress5=(cash-5*filled).sum(),stress15=(cash-15*filled).sum()))
    pd.DataFrame(rows).to_csv(root/"summary.csv",index=False)
    pairs=[]
    selections=[("mid","v3"),("mid","physical"),("physical","v3")]
    if daytime:selections.extend(("daytime",name) for name in ("v3","mid","physical"))
    for challenger,benchmark in selections:
        d=daily[challenger+"_cash"]-daily[benchmark+"_cash"]
        size=min(3,len(d));n=len(d);v=d.to_numpy();circ=np.r_[v,v[:size-1]]
        rng=np.random.default_rng(9441)
        bs=np.stack([circ[i:i+size] for i in range(n)])[rng.integers(n,size=(12000,(n+size-1)//size))].reshape(12000,-1)[:,:n].mean(axis=1)
        lo,hi=np.quantile(bs,[.025,.975])
        pairs.append(dict(challenger=challenger,benchmark=benchmark,days=n,delta_eur=d.sum(),mean_per_day=d.mean(),
            lower95_per_day=lo,upper95_per_day=hi,improved=(d>1).sum(),worsened=(d< -1).sum(),
            best_day=d.idxmax(),best_delta=d.max(),excluding_best=d.sum()-max(d.max(),0.),worst_day=d.idxmin(),worst_delta=d.min()))
    pd.DataFrame(pairs).to_csv(root/"paired.csv",index=False)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--daytime",action="store_true")
    report(parser.parse_args().daytime)
