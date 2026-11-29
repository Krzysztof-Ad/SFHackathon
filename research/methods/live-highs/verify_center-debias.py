"""Independent skeptic re-implementation of center-debias claim: tight14 + 0.25*clip(EWMA10 of daily mean(da-fair) up to D-1)."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from harness import load, evaluate, native_book, ladder_book, FEEDBACK
hours, residual, market = load()
day = hours.index.normalize()
T14 = 4.5 + 14 * np.linspace(0, 1, 10) ** 1.35
def shift(hl, lam):
    xbar = (hours.da - hours.fair).groupby(day).mean()
    cal = pd.date_range(xbar.index.min(), xbar.index.max(), freq="D", tz=xbar.index.tz)
    xbar = xbar.reindex(cal)
    B = xbar.ewm(halflife=hl, ignore_na=True).mean().shift(1)   # uses days <= D-1 only
    return lam * np.clip(B.reindex(day).fillna(0).to_numpy(), -20, 20)
def run(s, scale=1.0, fb=FEEDBACK):
    mw = 6.0 * scale
    return evaluate(hours, residual, ladder_book(hours.fair.to_numpy() + s, T14, mw, T14, mw), feedback=fb, native_scale=scale)
def daily(res): return res.pnl.groupby(day).sum()
sp = hours.spread.groupby(day).mean()
def rep(lbl, r, b):
    dd = daily(r) - daily(b); n = len(dd)
    t = lambda v: v.mean() / v.std(ddof=1) * np.sqrt(len(v))
    h1, h2 = dd.iloc[:n//2], dd.iloc[n//2:]; l60 = dd.iloc[-60:]
    top = dd.sort_values().iloc[:-3]
    print(f"{lbl:22} d {dd.sum():+10,.0f} t {t(dd):+.2f} q " + "/".join(f"{v.sum():+,.0f}" for v in np.array_split(dd, 4))
          + f" H1 {h1.sum():+,.0f} H2 {h2.sum():+,.0f} L60 {l60.sum():+,.0f} drop3 {top.sum():+,.0f} hi {dd[sp>30].sum():+,.0f} lo {dd[sp<-30].sum():+,.0f} gross {r.gross.sum()-b.gross.sum():+,.0f}", flush=True)
    return dd
z = np.zeros(len(hours))
base = evaluate(hours, residual, native_book(hours)); base2 = evaluate(hours, residual, native_book(hours), feedback=2*FEEDBACK)
base3 = evaluate(hours, residual, native_book(hours, 3.0), native_scale=3.0)
t14 = run(z); best = run(shift(10, .25))
rep("t14 vs nat", t14, base); rep("best vs nat", best, base); rep("best vs t14 (incr)", best, t14)
rep("best fb2 vs nat", run(shift(10, .25), fb=2*FEEDBACK), base2)
rep("t14 fb2 vs nat", run(z, fb=2*FEEDBACK), base2)
b3 = run(shift(10, .25), 3.0); t3 = run(z, 3.0)
rep("180 best vs nat3", b3, base3); rep("180 t14 vs nat3", t3, base3); rep("180 best vs t14", b3, t3)
for hl in [3, 10, 30]:
    for lam in [0.125, 0.25, 0.5]:
        rep(f"nbr hl{hl} lam{lam} vs t14", run(shift(hl, lam)), t14)
