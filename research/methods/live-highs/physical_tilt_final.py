"""Final physical tilt: forecast-only ridge S_hat (forecaster disagreement, levels, hour). Saves s_hat.parquet + coefficients."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
import physical_tilt as P
from harness import evaluate, native_book, ladder_book, summarize, NATIVE_OFFSETS, FEEDBACK
hours, residual = P.hours, P.residual
cols = [c for c in P.X if c.startswith(("dL", "dW", "dS", "wlev", "slev", "util", "h"))]
P.X = P.X[cols]
s_all = P.walk_forward(P.y.clip(-150, 150), 100.0)
s = s_all.reindex(hours.index)
s.rename("s_hat").to_frame().to_parquet("s_hat.parquet")
# Deployment fit on all realised live hours
tr = P.y.notna(); A = P.X[tr].to_numpy(); mu, sd = A.mean(0), A.std(0) + 1e-9
Z = (A - mu) / sd; yy = P.y[tr].clip(-150, 150).to_numpy()
b = np.linalg.solve(Z.T @ Z + 100 * len(Z) / 1000 * np.eye(Z.shape[1]), Z.T @ (yy - yy.mean()))
pd.DataFrame({"mu": mu, "sd": sd, "beta": b}, index=cols).assign(intercept=yy.mean()).to_csv("s_hat_coef.csv")
print("OOS corr", np.corrcoef(s, hours.spread)[0, 1])
x = hours.da - hours.fair
D = pd.get_dummies(pd.cut(x, [-1e9, -18, -4.5, 4.5, 18, 1e9])).astype(float).to_numpy()
bb, *_ = np.linalg.lstsq(np.c_[D, s], hours.spread.to_numpy(), rcond=None); print("bins+S coef", bb.round(3))
day = hours.index.normalize()
base = evaluate(hours, residual, native_book(hours)); b2 = evaluate(hours, residual, native_book(hours), feedback=2*FEEDBACK)
base3 = evaluate(hours, residual, native_book(hours, 3.0), native_scale=3.0)
mw = hours.cap.iloc[0] / 10; T14 = 4.5 + 14 * np.linspace(0, 1, 10) ** 1.35
hi = hours.spread.groupby(day).mean()
for lad, off in (("native", NATIVE_OFFSETS), ("tight14", T14)):
    for k in (1.0, 1.5, 2.0, 3.0):
        c = hours.fair.to_numpy() + k * s.to_numpy()
        r = evaluate(hours, residual, ladder_book(c, off, mw, off, mw))
        summarize(hours, r, base, f"{lad} k={k}")
        r2 = evaluate(hours, residual, ladder_book(c, off, mw, off, mw), feedback=2*FEEDBACK)
        net_hi = r.net.groupby(day).mean()[hi > 30].mean()
        print(f"   gross d {r.gross.sum()-base.gross.sum():,.0f} fb2x d {r2.pnl.sum()-b2.pnl.sum():,.0f} net on >+30 days {net_hi:.1f} (native {hours.net.groupby(day).mean()[hi>30].mean():.1f})")
        r3 = evaluate(hours, residual, ladder_book(c, off, 3*mw, off, 3*mw), native_scale=3.0)
        summarize(hours, r3, base3, f"   180 {lad} k={k}")
