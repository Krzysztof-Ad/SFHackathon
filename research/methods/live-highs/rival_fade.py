"""Fade yesterday's rival pressure: shift center by -k * clip(mean_D-1(residual clearing - fair))."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from harness import load, evaluate, native_book, ladder_book, summarize, FEEDBACK, NATIVE_OFFSETS
hours, residual, market = load()
R = pd.read_pickle("/tmp/rival_R.pkl")
day = hours.index.normalize()
D = R.groupby(day).x0.mean()
# D-1 must be the calendar previous day; mask gaps
prev = D.reindex(D.index - pd.Timedelta(days=1)).to_numpy()
lagd = pd.Series(prev, index=D.index)
print("days with lag:", lagd.notna().sum())
lag = lagd.reindex(day).fillna(0).to_numpy()
base = evaluate(hours, residual, native_book(hours))
base3 = evaluate(hours, residual, native_book(hours, 3.0), native_scale=3.0)
b2 = evaluate(hours, residual, native_book(hours), feedback=2 * FEEDBACK)
for k in (-0.1, -0.25, -0.5):
    for scale, b, lab in ((1, base, ""), (3, base3, " x3")):
        book = ladder_book(hours.fair.to_numpy() - k * np.clip(lag, -30, 30) * -1, NATIVE_OFFSETS, 6.0 * scale, NATIVE_OFFSETS, 6.0 * scale)
        summarize(hours, evaluate(hours, residual, book, native_scale=scale), b, f"fade k={k}{lab}")
# same-day hindsight check (NOT PIT): how much does fading today's x0 pay?
print("corr hourly x0 vs spread:", R.x0.corr(R.spread).round(3))
print(R.assign(b=pd.qcut(R.x0, 8)).groupby("b", observed=True).spread.agg(["mean", "count"]).round(1))
L = pd.Series(lag, index=hours.index)
print(R.assign(b=pd.qcut(L, 6, duplicates="drop")).groupby("b", observed=True)[["x0", "spread"]].mean().round(1))
