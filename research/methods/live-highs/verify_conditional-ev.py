"""Skeptic re-implementation of the conditional-ev rule: tight14 everywhere, midday (UTC window) sells moved to native outer offsets."""
import numpy as np, pandas as pd
from harness import load, evaluate, native_book, ladder_book, FEEDBACK
hours, residual, market = load()
L = np.linspace(0, 1, 10) ** 1.35
NAT = 4.5 + 30.5 * L; T14 = 4.5 + 14 * L
hod = hours.index.hour.to_numpy(); day = hours.index.normalize()
sp = hours.spread.groupby(day).mean()

def book(scale, lo, hi, base_off=T14):
    cap = 60 * scale; n = len(hours)
    so = np.tile(base_off, (n, 1)); smw = np.full((n, 10), cap / 10)
    outer = NAT[NAT >= 18]; o = np.concatenate([outer, np.full(10 - len(outer), 500.0)])
    w = np.where(np.arange(10) < len(outer), cap / len(outer), 0.0)
    m = (hod >= lo) & (hod <= hi)
    so[m] = o; smw[m] = w
    assert (smw.sum(1) <= cap + 1e-9).all()
    return ladder_book(hours.fair.to_numpy(), base_off, cap / 10, so, smw)

def stats(scale, fb, b, label):
    base = evaluate(hours, residual, native_book(hours, scale), feedback=fb, native_scale=scale)
    res = evaluate(hours, residual, b, feedback=fb, native_scale=scale)
    d = res.pnl.groupby(day).sum() - base.pnl.groupby(day).sum()
    t = lambda x: x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))
    h1, h2 = np.array_split(d, 2); q = np.array_split(d, 4)
    top3 = d.sort_values().iloc[:-3]
    print(f"{label:24} s{scale} fb{fb/FEEDBACK:.0f} d {d.sum():+10,.0f} t {t(d):+.2f} gross {res.gross.sum()-base.gross.sum():+10,.0f} "
          f"H {h1.sum():+,.0f}/{h2.sum():+,.0f} Q " + "/".join(f"{x.sum():+,.0f}" for x in q) +
          f" last60 {d.iloc[-60:].sum():+,.0f} hi {d[sp>30].sum():+,.0f} lo {d[sp<-30].sum():+,.0f} drop3best {top3.sum():+,.0f} t {t(top3):+.2f}")
    return d

out = {}
for scale in (1.0, 3.0):
    for fb in (FEEDBACK, 2 * FEEDBACK):
        stats(scale, fb, ladder_book(hours.fair.to_numpy(), T14, 6 * scale, T14, 6 * scale), "tight14")
        out[(scale, fb)] = stats(scale, fb, book(scale, 10, 15), "t14+mid10-15")
        stats(scale, fb, book(scale, 10, 15, NAT), "nat+mid10-15")
for lo, hi in [(9, 15), (10, 16), (11, 14), (10, 13), (12, 15), (8, 17), (9, 16), (11, 16)]:
    stats(1.0, FEEDBACK, book(1.0, lo, hi), f"t14+mid{lo}-{hi}")
    stats(3.0, FEEDBACK, book(3.0, lo, hi), f"t14+mid{lo}-{hi}")
# increment of midday move over tight14 alone, by half
for scale in (1.0, 3.0):
    b0 = evaluate(hours, residual, ladder_book(hours.fair.to_numpy(), T14, 6*scale, T14, 6*scale), native_scale=scale)
    b1 = evaluate(hours, residual, book(scale, 10, 15), native_scale=scale)
    inc = b1.pnl.groupby(day).sum() - b0.pnl.groupby(day).sum()
    h1, h2 = np.array_split(inc, 2)
    print(f"increment over t14 s{scale}: {inc.sum():+,.0f} t {inc.mean()/(inc.std(ddof=1)/np.sqrt(len(inc))):+.2f} halves {h1.sum():+,.0f}/{h2.sum():+,.0f} last60 {inc.iloc[-60:].sum():+,.0f}")
