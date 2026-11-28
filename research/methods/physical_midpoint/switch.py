"""Compare deterministic V3/physical switches with their unchanging midpoint before prospective grading."""
from pathlib import Path
import json
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
FEATURES=("uncertainty","ramp","pricegap","headgap")
WINDOWS={
    "discovery_first":("2025-04-12","2025-04-26"),
    "discovery_second":("2025-04-27","2025-05-11"),
    "holdout_first":("2025-05-16","2025-05-28"),
    "holdout_second":("2025-05-29","2025-06-08"),
}

def evaluate():
    """Freeze median splits in discovery and score switches on complete future days."""
    f=pd.read_parquet(HERE/"switch-panel.parquet")
    discovery=f.loc["2025-04-12":"2025-05-11"]
    thresholds=discovery[list(FEATURES)].median().to_dict()
    if f[list(FEATURES)].isna().any().any():raise ValueError("Incomplete gate predictors")
    ranks=[]
    for feature in FEATURES:
        high=f[feature]>=thresholds[feature]
        for mode,regime in (("high",high),("low",~high)):
            name=f"{feature}_{mode}"
            f[name]=f.physical.where(regime,f.v3)
            parts=[]
            for label in ("discovery_first","discovery_second"):
                lo,hi=WINDOWS[label];sub=f.loc[lo:hi]
                paired=(sub[name]-sub.mid).groupby(sub.index.normalize()).sum()
                parts.append(paired.mean())
            ranks.append(dict(name=name,feature=feature,mode=mode,threshold=thresholds[feature],worst_fold=min(parts),mean_fold=np.mean(parts),first=parts[0],second=parts[1]))
    training=pd.DataFrame(ranks).sort_values(["worst_fold","mean_fold","name"],ascending=[False,False,True])
    winner=training.iloc[0]
    training.to_csv(HERE/"switch-calibration.csv",index=False)
    (HERE/"switch-frozen.json").write_text(json.dumps(winner.to_dict(),indent=2))
    rules=["v3","physical","mid",*training.name]
    rows=[];regimes=[];blocks=[]
    for window,(lo,hi) in WINDOWS.items():
        x=f.loc[lo:hi].copy()
        daily=x[rules].groupby(x.index.normalize()).sum()
        for name in rules:
            d=daily[name]-daily.mid
            eq=np.r_[0.,daily[name].cumsum()]
            rows.append(dict(window=window,name=name,n_days=len(daily),eur=daily[name].sum(),delta_mid=d.sum(),delta_v3=(daily[name]-daily.v3).sum(),positive=(daily[name]>0).sum(),win_mid=(d>1).sum(),loss_mid=(d< -1).sum(),remove_best=d.sum()-max(d.max(),0.),worst=daily[name].min(),drawdown=(np.maximum.accumulate(eq)-eq).max()))
        for feat,threshold in thresholds.items():
            high=x[feat]>=threshold
            for value,part in x.groupby(high):
                ph=part.physical-part.v3;mid=part.mid-part.v3
                regimes.append(dict(window=window,feature=feat,bin="high" if value else "low",n=len(part),thermal_v3_per_hour=ph.mean(),mid_v3_per_hour=mid.mean(),bid_disagreement=part.pricegap.mean(),actual_position_disagreement=(part.v3_mwh-part.physical_mwh).abs().mean()))
            # Compare high and low within fixed UTC blocks. Weight block differences by product count.
            for block,part in x.groupby(x.index.hour//6):
                high=part[feat]>=threshold
                delta=part.physical-part.v3
                blocks.append(dict(window=window,feature=feat,block=block*6,n=len(part),high_n=high.sum(),low_n=(~high).sum(),high_minus_low=delta[high].mean()-delta[~high].mean()))
    pd.DataFrame(rows).to_csv(HERE/"switch-results.csv",index=False)
    pd.DataFrame(regimes).to_csv(HERE/"switch-regimes.csv",index=False)
    pd.DataFrame(blocks).to_csv(HERE/"switch-blocks.csv",index=False)
    out=f[["v3","physical","mid",winner["name"]]].copy()
    out.to_parquet(HERE/"selected-switch.parquet")
    d=(out.loc["2025-05-16":,winner["name"]]-out.loc["2025-05-16":,"mid"])
    v=d.groupby(d.index.normalize()).sum().to_numpy()
    uncertainty=[]
    rng=np.random.default_rng(5810)
    for length in (3,7):
        n=len(v);extended=np.r_[v,v[:length-1]]
        blocks=np.stack([extended[i:i+length] for i in range(n)])
        samples=blocks[rng.integers(n,size=(12000,(n+length-1)//length))].reshape(12000,-1)[:,:n].mean(axis=1)
        lo,hi=np.quantile(samples,[.025,.975])
        uncertainty.append(dict(block_days=length,days=n,paired_total=v.sum(),paired_mean=v.mean(),lower95_per_day=lo,upper95_per_day=hi,excluding_largest_two=v.sum()-sum(sorted(v)[-2:])))
    pd.DataFrame(uncertainty).to_csv(HERE/"switch-uncertainty.csv",index=False)
    print(training.round(1).to_string(index=False))
    print(pd.DataFrame(rows).query("name in ['mid','v3','physical',@winner['name']]").to_string(index=False))

if __name__=="__main__":
    evaluate()
