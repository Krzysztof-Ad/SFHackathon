"""Skeptic re-implementation of the rival-pressure fade: center = fair - k*clip(mean_{D-1}(p0 - fair), +/-30)."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from harness import load, evaluate, native_book, ladder_book, clear, FEEDBACK, NATIVE_OFFSETS
hours, residual, market = load()
e = np.empty(0)
p0 = np.array([clear(c, e, e, e, e)[0] for c in residual])
day = hours.index.normalize()
x0d = pd.Series(p0 - hours.fair.to_numpy(), index=hours.index).groupby(day).mean()
lagd = pd.Series(x0d.reindex(x0d.index - pd.Timedelta(days=1)).to_numpy(), index=x0d.index)
lag = lagd.reindex(day).fillna(0).to_numpy()
print("days", len(x0d), "with lag", lagd.notna().sum())
sp = hours.spread.groupby(day).mean()

def stats(res, base, lab):
    d = res.pnl.groupby(day).sum() - base.pnl.groupby(day).sum()
    dg = res.gross.groupby(day).sum() - base.gross.groupby(day).sum()
    t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
    h = np.array_split(d, 2); q = np.array_split(d, 4)
    l60 = d.iloc[-60:]; t60 = l60.mean() / (l60.std(ddof=1) / np.sqrt(60))
    drop = d.sort_values().iloc[:-3]
    print(f"{lab:16} d {d.sum():+9,.0f} t {t:+.2f} gross {dg.sum():+9,.0f} halves {h[0].sum():+,.0f}/{h[1].sum():+,.0f} "
          f"q {'/'.join(f'{x.sum():+,.0f}' for x in q)} last60 {l60.sum():+,.0f} (t {t60:+.2f}) drop3 {drop.sum():+,.0f} "
          f">30 {d[sp > 30].sum():+,.0f} <-30 {d[sp < -30].sum():+,.0f}")
    return d

base = evaluate(hours, residual, native_book(hours))
base3 = evaluate(hours, residual, native_book(hours, 3.0), native_scale=3.0)
b2 = evaluate(hours, residual, native_book(hours), feedback=2 * FEEDBACK)
for k in (0.1, 0.25, 0.4, 0.5):
    c = hours.fair.to_numpy() - k * np.clip(lag, -30, 30)
    bk = ladder_book(c, NATIVE_OFFSETS, 6.0, NATIVE_OFFSETS, 6.0)
    stats(evaluate(hours, residual, bk), base, f"k={k} 60")
    if k == 0.25:
        stats(evaluate(hours, residual, bk, feedback=2 * FEEDBACK), b2, f"k={k} 60 fb2x")
        bk3 = ladder_book(c, NATIVE_OFFSETS, 18.0, NATIVE_OFFSETS, 18.0)
        stats(evaluate(hours, residual, bk3, native_scale=3.0), base3, f"k={k} 180")
# trend confound: constant shift by expanding past mean of x0 (walk-forward), no lag-specific info
past = x0d.shift(1).expanding().mean().reindex(day).fillna(0).to_numpy()
bk = ladder_book(hours.fair.to_numpy() - 0.25 * np.clip(past, -30, 30), NATIVE_OFFSETS, 6.0, NATIVE_OFFSETS, 6.0)
stats(evaluate(hours, residual, bk), base, "expmean k=.25")
