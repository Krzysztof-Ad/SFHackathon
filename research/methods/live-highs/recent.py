"""Grade the live rule and center de-bias variants on the most recent settled days (and the full sample)."""
import warnings; warnings.filterwarnings("ignore")
import sys
import numpy as np, pandas as pd
import combo
from harness import evaluate, native_book, FEEDBACK

hours, residual = combo.hours, combo.residual
day = hours.index.normalize()
start = pd.Timestamp(sys.argv[1], tz="UTC") if len(sys.argv) > 1 else pd.Timestamp("2026-05-26", tz="UTC")

# Point-in-time bias signals per delivery day D.
x = (hours.da - hours.fair)
xbar = x.groupby(day).mean()
cal = pd.date_range(xbar.index.min(), xbar.index.max(), freq="D")
e_full = (hours.settle - hours.fair).groupby(day).mean().reindex(cal)          # full-day settle - fair
morning = hours.index.hour < 12
e_morn = (hours.settle - hours.fair)[morning].groupby(day[morning]).mean().reindex(cal)


def ewm_lag(series, halflife, lag):
    return series.reindex(cal).ewm(halflife=halflife, ignore_na=True).mean().shift(lag)


def shift_for(kind, hl):
    if kind == "x":      # EWMA of daily mean (clearing - fair) through D-1
        s = ewm_lag(xbar, hl, 1)
    elif kind == "e":    # settle - fair: EWMA of full days through D-2, blended with the D-1 morning
        s = 0.5 * ewm_lag(e_full, hl, 2) + 0.5 * e_morn.shift(1).fillna(ewm_lag(e_full, hl, 2))
    elif kind == "e2":   # settle - fair: EWMA of full days through D-2 only
        s = ewm_lag(e_full, hl, 2)
    return s.reindex(day).fillna(0.0).to_numpy()


def run(label, scale, base, lam=0.0, kind="x", hl=5, cap=25.0, **kw):
    bid, bv, ask, sv = combo.book(scale, **kw)
    if lam:
        sh = (lam * np.clip(shift_for(kind, hl), -cap, cap))[:, None]
        bid, ask = bid + sh, ask + sh
    res = evaluate(hours, residual, (bid, bv, ask, sv), native_scale=scale)
    d = (res.pnl - base.pnl).groupby(day).sum()
    rec = d[d.index >= start]
    spread = hours.spread.groupby(day).mean()
    t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
    q = "/".join(f"{v.sum()/1e3:+.0f}" for v in np.array_split(d[d.index < start], 4))
    print(f"{label:30} {int(60*scale):>3}MW all d {d.sum()/1e3:>+7.0f}k t {t:+.2f} q {q} | recent d {rec.sum()/1e3:>+6.0f}k "
          f"tot {res.pnl[day >= start].sum()/1e3:>+6.0f}k net {res.net[day >= start].mean():+.1f} hi {rec[spread.reindex(rec.index) > 30].sum()/1e3:+.0f} lo {rec[spread.reindex(rec.index) < -30].sum()/1e3:+.0f}", flush=True)


if __name__ == "__main__":
    for scale in (1.0, 3.0):
        base = evaluate(hours, residual, native_book(hours, scale), native_scale=scale)
        print(f"--- {int(60*scale)} MW: native recent total {base.pnl[day >= start].sum()/1e3:+.0f}k over {(day >= start).sum()/24:.0f} days, all {base.pnl.sum()/1e3:,.0f}k")
        run("tight14", scale, base, midday=None)
        run("tight14+mid", scale, base)
        run("LIVE t14+mid k.5c10", scale, base, k=0.5, clip=10)
        for kind in ("x", "e", "e2"):
            for hl in (3, 10):
                for lam in (0.25, 0.5, 1.0):
                    run(f"LIVE+debias {kind} hl{hl} lam{lam}", scale, base, lam=lam, kind=kind, hl=hl, k=0.5, clip=10)
