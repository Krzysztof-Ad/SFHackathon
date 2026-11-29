"""Combine the verified ladder, midday-sell and physical-tilt rules and stress them at 60 and 180 MW."""
import warnings; warnings.filterwarnings("ignore")
import sys
import numpy as np, pandas as pd
from harness import load, evaluate, native_book, FEEDBACK, NATIVE_OFFSETS

hours, residual, market = load()
L = np.linspace(0, 1, 10) ** 1.35
s_hat = pd.read_parquet("s_hat.parquet").s_hat.reindex(hours.index).fillna(0.0).to_numpy()
hr = hours.index.hour.to_numpy()
day = hours.index.normalize()
dspread = hours.spread.groupby(day).mean()


def book(scale=1.0, buy=(4.5, 14), sell=(4.5, 14), k=0.0, midday=(10, 15), mid_min=18.0, clip=1e9):
    """Per-hour rungs: ladders around fair + k*S_hat; in midday hours all sell MW sits on native offsets >= mid_min."""
    H = len(hours); mw = 6.0 * scale
    c = hours.fair.to_numpy() + k * np.clip(s_hat, -clip, clip)
    bid = c[:, None] - (buy[0] + buy[1] * L)[None, :]
    ask = c[:, None] + (sell[0] + sell[1] * L)[None, :]
    bv = np.full((H, 10), mw); sv = np.full((H, 10), mw)
    if midday:
        m = (hr >= midday[0]) & (hr <= midday[1])
        outer = NATIVE_OFFSETS[NATIVE_OFFSETS >= mid_min]
        ask[m] = 1e6; sv[m] = 0.0
        ask[np.ix_(m, range(len(outer)))] = c[m, None] + outer[None, :]
        sv[np.ix_(m, range(len(outer)))] = 10 * mw / len(outer)
    return bid, bv, ask, sv


def report(label, **kw):
    out = []
    for scale in (1.0, 3.0):
        for fb in (1, 2):
            base = evaluate(hours, residual, native_book(hours, scale), feedback=fb * FEEDBACK, native_scale=scale)
            res = evaluate(hours, residual, book(scale, **kw), feedback=fb * FEEDBACK, native_scale=scale)
            d = (res.pnl - base.pnl).groupby(day).sum()
            if fb == 1:
                t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
                q = [x.sum() for x in np.array_split(d, 4)]
                out.append(f"{int(60*scale):>3}MW d {d.sum()/1e3:>+7.0f}k t {t:+.2f} q " + "/".join(f"{x/1e3:+.0f}" for x in q)
                           + f" hi {d[dspread > 30].sum()/1e3:+.0f} lo {d[dspread < -30].sum()/1e3:+.0f} last60 {d.iloc[-60:].sum()/1e3:+.0f}"
                           + f" ex3 {(d.sum()-d.nlargest(3).sum())/1e3:+.0f} worstday {res.pnl.groupby(day).sum().min()/1e3:+.0f} tot {res.pnl.sum()/1e3:,.0f}")
            else:
                out.append(f"fb2x {d.sum()/1e3:+.0f}k h2 {d.iloc[len(d)//2:].sum()/1e3:+.0f}")
    print(f"{label:34} " + " | ".join(out), flush=True)


if __name__ == "__main__":
    report("tight14", midday=None)
    report("tight14+mid")
    report("b14 s20", sell=(4.5, 20), midday=None)
    report("b14 s20+mid", sell=(4.5, 20))
    report("b2/14 s17+mid", buy=(2, 14), sell=(4.5, 17))
    for k in (0.25, 0.5, 1.0):
        report(f"tight14+mid k={k}", k=k)
    report("tight14 k=0.5 nomid", k=0.5, midday=None)
    report("tight14+mid k=0.5 clip10", k=0.5, clip=10)
    report("b14 s20+mid k=0.5", sell=(4.5, 20), k=0.5)
    report("tight14+mid(10-13)", midday=(10, 13))
    report("tight14+mid min12", mid_min=12.0)
