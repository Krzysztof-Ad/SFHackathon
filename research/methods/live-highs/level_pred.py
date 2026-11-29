"""Day-level spread predictor from point-in-time trailing means of its two components (physical, non-physical).

Fit on days before the 180 MW phase, then check it on the 180 MW days and in the local fixed-price book test.
"""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from crowd_profile import residual_frame

R = residual_frame()
d = R.groupby(R.index.normalize())[["spread", "phys", "resid"]].mean()
cal = pd.date_range(d.index.min(), d.index.max(), freq="D")
d = d.reindex(cal)
feat = pd.DataFrame(index=cal)
for n in (7, 14, 30):
    feat[f"phys{n}"] = d.phys.rolling(n, min_periods=max(3, n // 2)).mean().shift(2)
    feat[f"resid{n}"] = d.resid.rolling(n, min_periods=max(3, n // 2)).mean().shift(2)
cut = pd.Timestamp("2026-11-23", tz="UTC")
for cols in (["phys14", "resid14"], ["phys7", "resid7"], ["phys30", "resid30"], ["phys14", "resid7"]):
    ok = feat[cols].notna().all(1) & d.spread.notna()
    tr = ok & (cal < cut); te = ok & (cal >= cut)
    for name, mask in (("all pre-180", tr), ("60 MW era only", tr & (cal >= pd.Timestamp("2025-07-31", tz="UTC")))):
        X = np.c_[feat.loc[mask, cols], np.ones(mask.sum())]; b, *_ = np.linalg.lstsq(X, d.spread[mask], rcond=None)
        pred = np.c_[feat.loc[te, cols], np.ones(te.sum())] @ b
        y = d.spread[te]
        print(f"{cols} fit {name:15} n {mask.sum():3d} coef {np.round(b, 2)} in-sample corr {np.corrcoef(X @ b, d.spread[mask])[0,1]:+.2f} | 180 MW era: corr(pred, daily spread) {np.corrcoef(pred, y)[0,1]:+.2f} "
              f"pred mean {pred.mean():+.1f} actual mean {y.mean():+.1f}; pred last 10 days {np.round(pred[-10:], 0)} actual {np.round(y.to_numpy()[-10:], 0)}")
te = (cal >= cut) & feat.resid14.notna()
print("180 era trailing means (latest):", feat.loc[te, ["phys7", "resid7", "phys14", "resid14"]].tail(4).round(1).to_string())
feat.to_pickle("level_feat.pkl")
