"""PIT ladder-center corrections: center = fair + lam * clip(trailing bias). Family: center shift."""
import numpy as np, pandas as pd
from harness import load, evaluate, native_book, ladder_book, NATIVE_OFFSETS, FEEDBACK

hours, residual, market = load()
day = hours.index.normalize()
TIGHT = 4.5 + 14 * np.linspace(0, 1, 10) ** 1.35
H = hours.copy(); H["x"] = H.da - H.fair; H["e"] = H.settle - H.fair; H["hr"] = H.index.hour
# daily series on a full calendar (gaps -> NaN)
cal = pd.date_range(day.min(), day.max(), freq="D", tz=day.tz)
xd = H.x.groupby(day).mean().reindex(cal)                       # D-1 fully known at gate
e_am = H.e[H.hr < 12].groupby(day[H.hr < 12]).mean().reindex(cal)  # D-1 00..11 known
e_full = H.e.groupby(day).mean().reindex(cal)                    # known for <= D-2
xh = H.pivot_table(index=day, columns="hr", values="x").reindex(cal)

def ewm_lag(s, hl, lag=1):
    return s.ewm(halflife=hl, ignore_na=True).mean().shift(lag)

def feat(kind, hl):
    if kind == "x": f = ewm_lag(xd, hl)
    elif kind == "e":  # blend: D-1 morning residual + EWMA of full days <= D-2
        f = 0.5 * e_am.shift(1).fillna(ewm_lag(e_full, hl, 2)) + 0.5 * ewm_lag(e_full, hl, 2)
    elif kind == "xh":
        g = xh.ewm(halflife=hl, ignore_na=True).mean().shift(1)
        return g.stack().reindex(pd.MultiIndex.from_arrays([day, H.hr])).to_numpy()
    return f.reindex(day).to_numpy()

def stats(res, base, d3=None):
    dd = res.pnl.groupby(day).sum() - base.pnl.groupby(day).sum()
    sp = hours.spread.groupby(day).mean()
    t = dd.mean() / dd.std(ddof=1) * np.sqrt(len(dd))
    q = [h.sum() for h in np.array_split(dd, 4)]
    return dict(d=dd.sum(), t=t, q=q, hi=dd[sp > 30].sum(), lo=dd[sp < -30].sum(),
                gross=res.gross.sum() - base.gross.sum())

def run(shift, offs, scale=1.0, fb=FEEDBACK, base=None):
    s = np.nan_to_num(shift)
    mw = 6.0 * scale
    book = ladder_book(hours.fair.to_numpy() + s, offs, mw, offs, mw)
    return evaluate(hours, residual, book, feedback=fb, native_scale=scale)

if __name__ == "__main__":
    import sys
    base = evaluate(hours, residual, native_book(hours))
    rows = []
    def rep(label, shift, offs):
        r = stats(run(shift, offs), base)
        rows.append((label, r))
        print(f"{label:34} d {r['d']:>+10,.0f} t {r['t']:+.2f} q " + "/".join(f"{v:+,.0f}" for v in r['q'])
              + f" hi {r['hi']:+,.0f} lo {r['lo']:+,.0f} gross {r['gross']:+,.0f}", flush=True)
    zero = np.zeros(len(hours))
    rep("native-ladder fair", zero, NATIVE_OFFSETS)
    rep("tight14 fair", zero, TIGHT)
    for kind in ["x", "e", "xh"]:
        for hl in [3, 10, 30]:
            f = feat(kind, hl)
            for lam in [0.25, 0.5, 1.0]:
                for offs, nm in [(NATIVE_OFFSETS, "nat"), (TIGHT, "t14")]:
                    rep(f"{kind} hl{hl} lam{lam} {nm}", lam * np.clip(f, -20, 20), offs)
