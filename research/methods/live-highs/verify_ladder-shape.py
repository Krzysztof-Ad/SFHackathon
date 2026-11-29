"""Skeptic re-implementation of the ladder-shape claim: asymmetric tight ladder around unchanged V3 fair."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np
from harness import load, evaluate, native_book, ladder_book, FEEDBACK
hours, residual, market = load()
day = hours.index.normalize(); spd = hours.spread.groupby(day).mean()
L = np.linspace(0, 1, 10) ** 1.35
def stats(r, b, rfb, bfb):
    d = (r.pnl.groupby(day).sum() - b.pnl.groupby(day).sum())
    n = len(d); h = n // 2
    top3 = d.nlargest(3).sum()
    dd = d.drop(d.nlargest(3).index)
    return dict(d=d.sum(), t=d.mean()/d.std(ddof=1)*np.sqrt(n), h1=d.iloc[:h].sum(), h2=d.iloc[h:].sum(),
                q="/".join(f"{x.sum():+.0f}" for x in np.array_split(d, 4)), last60=d.iloc[-60:].sum(),
                t_last60=d.iloc[-60:].mean()/d.iloc[-60:].std(ddof=1)*np.sqrt(60),
                hi=d[spd > 30].sum(), lo=d[spd < -30].sum(), gross=r.gross.sum()-b.gross.sum(),
                fb2=rfb.pnl.sum()-bfb.pnl.sum(), drop3=dd.sum(), t_drop3=dd.mean()/dd.std(ddof=1)*np.sqrt(len(dd)), n=n)
cache = {}
def base(sc):
    if sc not in cache:
        nb = native_book(hours, float(sc))
        cache[sc] = (evaluate(hours, residual, nb, native_scale=float(sc)),
                     evaluate(hours, residual, nb, feedback=2*FEEDBACK, native_scale=float(sc)))
    return cache[sc]
def run(bb, bs, sb, ss, sc):
    mw = np.full(10, 6.0*sc)
    book = ladder_book(hours.fair.values, bb + bs*L, mw, sb + ss*L, mw)
    b, bf = base(sc)
    r = evaluate(hours, residual, book, native_scale=float(sc)); rf = evaluate(hours, residual, book, feedback=2*FEEDBACK, native_scale=float(sc))
    return stats(r, b, rf, bf)
cfgs = [(4.5, 30.5, 4.5, 30.5), (2, 14, 4.5, 17), (4.5, 14, 4.5, 20), (2, 14, 4.5, 20), (3, 12, 4.5, 20), (1, 14, 4.5, 17), (2, 16, 4.5, 17), (2, 14, 3, 17), (2, 14, 6, 17), (2, 12, 4.5, 15)]
for sc in (1, 3):
    for c in cfgs:
        o = run(*c, sc)
        print(sc, c, " ".join(f"{k}={v:+.0f}" if isinstance(v, float) and abs(v) > 10 else f"{k}={v:.2f}" if isinstance(v, float) else f"{k}={v}" for k, v in o.items()), flush=True)
