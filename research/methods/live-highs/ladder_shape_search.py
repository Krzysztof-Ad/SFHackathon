"""Ladder-shape family: grid of symmetric/asymmetric shapes around the V3 center, 60 MW and 180 MW proxy."""
import itertools, sys, numpy as np, pandas as pd
from harness import load, evaluate, native_book, ladder_book, FEEDBACK
hours, residual, market = load()
day = hours.index.normalize(); spd = hours.spread.groupby(day).mean()
def offs(b, s, p=1.35): return b + s * np.linspace(0, 1, 10) ** p
def wts(k, cap):  # front-loaded weights: w_i ~ exp(-k*i/9), sum = cap
    w = np.exp(-k * np.arange(10) / 9); return cap * w / w.sum()
base = {1: evaluate(hours, residual, native_book(hours)), 3: evaluate(hours, residual, native_book(hours, 3.0), native_scale=3.0)}
base2 = {1: evaluate(hours, residual, native_book(hours), feedback=2*FEEDBACK)}
bd = {k: v.pnl.groupby(day).sum() for k, v in base.items()}
def run(cfg, sc=1, fb2=False):
    bb, bs, bk, sb, ss, sk = cfg
    book = ladder_book(hours.fair, offs(bb, bs), wts(bk, 60*sc), offs(sb, ss), wts(sk, 60*sc))
    r = evaluate(hours, residual, book, native_scale=float(sc))
    d = r.pnl.groupby(day).sum() - bd[sc]
    out = dict(cfg=cfg, sc=sc, d=d.sum(), t=d.mean()/d.std(ddof=1)*np.sqrt(len(d)), h1=d.iloc[:149].sum(), h2=d.iloc[149:].sum(),
               q="/".join(f"{x.sum():+.0f}" for x in np.array_split(d, 4)), hi=d[spd > 30].sum(), lo=d[spd < -30].sum(),
               gross=r.gross.sum() - base[sc].gross.sum())
    if fb2:
        r2 = evaluate(hours, residual, book, feedback=2*FEEDBACK, native_scale=float(sc))
        out["d_fb2"] = r2.pnl.sum() - (base2[1].pnl.sum() if sc == 1 else evaluate(hours, residual, native_book(hours, 3.0), feedback=2*FEEDBACK, native_scale=3.0).pnl.sum())
    return out
if __name__ == "__main__":
    sc = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    rows = []
    grid = []
    for bb, bs, bk in [(4.5, 30.5, 0), (4.5, 14, 0), (2, 14, 0), (2, 20, 0), (0, 14, 0), (2, 14, 1), (2, 20, 1), (4.5, 20, 0), (0, 20, 1)]:
        for sb, ss, sk in [(4.5, 30.5, 0), (4.5, 14, 0), (8, 22, 0), (10, 25, 0), (2, 14, 0), (8, 30, 0), (4.5, 20, 0)]:
            grid.append((bb, bs, bk, sb, ss, sk))
    for cfg in grid:
        o = run(cfg, sc); rows.append(o)
        print(f"{str(cfg):38} d {o['d']:+9.0f} t {o['t']:+.2f} h1 {o['h1']:+8.0f} h2 {o['h2']:+8.0f} q {o['q']} hi {o['hi']:+8.0f} lo {o['lo']:+8.0f}", flush=True)
    pd.DataFrame(rows).to_pickle(f"/tmp/ladder_shape_{sc}.pkl")
