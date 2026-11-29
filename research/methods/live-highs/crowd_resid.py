"""Is the non-physical part of the spread (a proxy for the teams' aggregate net position) persistent?

resid = spread - b * (realised residual-load error) - c * (thermal available - announced), fitted on a
trailing window. If teams hold persistent positions, resid(D-2) and resid(D-1, 00..11 UTC) predict resid(D).
"""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from harness import load

_, _, m = load()
m = m[m.realised_available == 1].copy()
W = np.array([0.665, 0.212, 0.053, 0.070]); S = np.array([0.368, 0.070, 0.374, 0.188])
m["eR"] = (m.demand_mw - m[[f"load_forecaster_{i}" for i in range(1, 5)]].mean(1)) \
    - (m.wind_mw - m[[f"wind_forecaster_{i}" for i in range(1, 5)]].to_numpy() @ W) \
    - (m.solar_mw - m[[f"solar_forecaster_{i}" for i in range(1, 5)]].to_numpy() @ S)
m["eT"] = m.thermal_available_mw - m.thermal_announced_mw
m["spread"] = m.settlement - m.day_ahead
m = m.dropna(subset=["spread", "eR", "eT"])
for name, per in {"20MW Jan-Jul25": ("2025-01-01", "2025-07-30"), "60MW Aug25-Feb26": ("2025-08-01", "2026-02-28"), "60MW Mar-Aug26": ("2026-03-01", "2026-09-30")}.items():
    s = m.loc[per[0]:per[1]]
    X = np.c_[s.eR, s.eT, np.ones(len(s))]
    b, *_ = np.linalg.lstsq(X, s.spread, rcond=None)
    r = pd.Series(s.spread.to_numpy() - X @ b, index=s.index)
    day = r.groupby(r.index.normalize()).mean()
    ac = [r.autocorr(k) for k in (1, 2, 24, 48, 72, 168)]
    print(f"{name}: n {len(s)} coef eR {b[0]:.4f} eT {b[1]:.4f} c {b[2]:+.1f} | spread sd {s.spread.std():.1f} resid sd {r.std():.1f} R2 {1 - r.var()/s.spread.var():.3f} "
          f"| resid autocorr lag1h {ac[0]:.2f} 2h {ac[1]:.2f} 24h {ac[2]:.2f} 48h {ac[3]:.2f} 72h {ac[4]:.2f} 168h {ac[5]:.2f} | daily-mean resid sd {day.std():.1f} ac1 {day.autocorr(1):.2f} ac2 {day.autocorr(2):.2f} ac7 {day.autocorr(7):.2f}")
    hr = r.groupby(r.index.hour).mean()
    print("   resid mean by hour:", np.round(hr.to_numpy(), 1))
    # does the lagged residual predict the SPREAD (what we trade)?
    lag48 = r.reindex(r.index - pd.Timedelta(hours=48)).to_numpy()
    dm = day.reindex(r.index.normalize() - pd.Timedelta(days=2)).to_numpy()
    ok = np.isfinite(lag48) & np.isfinite(dm)
    print(f"   corr(spread, resid same hour D-2) {np.corrcoef(s.spread.to_numpy()[ok], lag48[ok])[0,1]:+.3f}  corr(spread, resid day-mean D-2) {np.corrcoef(s.spread.to_numpy()[ok], dm[ok])[0,1]:+.3f} "
          f" corr(resid, resid D-2 same hour) {np.corrcoef(r.to_numpy()[ok], lag48[ok])[0,1]:+.3f}")
