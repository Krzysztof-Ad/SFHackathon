"""Ablation of the physical tilt predictor: feature groups and daily-mean vs hourly S_hat."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
import physical_tilt as P
from harness import evaluate, native_book, ladder_book, summarize, NATIVE_OFFSETS
hours, residual = P.hours, P.residual
Xfull = P.X.copy()
groups = {
 "lag": [c for c in Xfull if c.startswith(("m1_", "d2_", "sh2_"))],
 "fcst": [c for c in Xfull if c.startswith(("dL", "dW", "dS", "wlev", "slev", "util", "h"))],
}
base = evaluate(hours, residual, native_book(hours))
mw = hours.cap.iloc[0] / 10
day = hours.index.normalize()
s_all = pd.read_parquet("s_hat.parquet").s_hat
for g, cols in groups.items():
    P.X = Xfull[cols]
    s = P.walk_forward(P.y.clip(-150, 150), 100.0).reindex(hours.index)
    print(g, "corr", round(np.corrcoef(s, hours.spread)[0, 1], 3))
    res = evaluate(hours, residual, ladder_book(hours.fair.to_numpy() + 2 * s.to_numpy(), NATIVE_OFFSETS, mw, NATIVE_OFFSETS, mw))
    summarize(hours, res, base, f"native k=2 {g}")
P.X = Xfull
beta_cols = Xfull.columns
sd = s_all.groupby(day).transform("mean")
for lab, s in (("dailymean", sd), ("intraday", s_all - sd)):
    res = evaluate(hours, residual, ladder_book(hours.fair.to_numpy() + 2 * s.to_numpy(), NATIVE_OFFSETS, mw, NATIVE_OFFSETS, mw))
    summarize(hours, res, base, f"native k=2 {lab}")
# coefficient view, full-sample fit (descriptive only)
A = Xfull[P.y.notna()].to_numpy(); mu, sdv = A.mean(0), A.std(0) + 1e-9
Z = (A - mu) / sdv; yy = P.y[P.y.notna()].clip(-150, 150).to_numpy()
b = np.linalg.solve(Z.T @ Z + 0.1 * len(Z) * np.eye(Z.shape[1]) / 1, Z.T @ (yy - yy.mean()))
print(pd.Series(b, beta_cols).sort_values(key=abs, ascending=False).head(12).round(2))
