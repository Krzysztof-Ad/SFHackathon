"""Does the trailing within-day spread profile predict the next day's profile? Walk-forward position test.

profile(D, h) = EWMA across days <= D-2 of (spread_h - that day's mean spread). Position = clip(c * profile, +-cap).
P&L charges our own settlement feedback (0.0179 EUR/MWh per MW). Local data only.
"""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from crowd_profile import residual_frame

R = residual_frame()
day = R.index.normalize()
for col in ("spread", "resid"):
    R[f"dev_{col}"] = R[col] - R[col].groupby(day).transform("mean")
FB = 0.0179


def profile(col, hl, lag=2):
    wide = R[f"dev_{col}"].groupby([day, R.index.hour]).mean().unstack()
    cal = pd.date_range(wide.index.min(), wide.index.max(), freq="D")
    return wide.reindex(cal).ewm(halflife=hl, min_periods=7, ignore_na=True).mean().shift(lag).stack()


def test(label, col, hl, c, cap, start, end, static=None):
    prof = profile(col, hl)
    key = list(zip(day, R.index.hour))
    p = prof.reindex(key).to_numpy()
    if static is not None:
        p = 0.5 * np.nan_to_num(p) + 0.5 * static[R.index.hour]
    m = (R.index >= start) & (R.index < end) & np.isfinite(p)
    net = np.clip(c * p[m], -cap, cap)
    pnl = pd.Series(net * (R.spread[m].to_numpy() - FB * net), index=R.index[m]).groupby(day[m]).sum()
    cc = np.corrcoef(p[m], R.dev_spread[m])[0, 1]
    q = [x.sum() / 1e3 for x in np.array_split(pnl, 4)]
    print(f"{label:44} {len(pnl):3d} days corr(profile, next dev) {cc:+.3f} | total {pnl.sum()/1e3:>+7,.0f}k per day {pnl.mean()/1e3:>+5.1f}k t {pnl.mean() / (pnl.std(ddof=1) / np.sqrt(len(pnl))):+.2f} "
          f"quarters {' '.join(f'{v:+.0f}' for v in q)} worst {pnl.min()/1e3:+.0f}k |net| {np.abs(net).mean():.0f}", flush=True)


E60 = (pd.Timestamp("2025-08-15", tz="UTC"), pd.Timestamp("2026-11-23", tz="UTC"))
E180 = (pd.Timestamp("2026-12-07", tz="UTC"), pd.Timestamp("2030-01-01", tz="UTC"))
for hl in (5, 10, 20, 40):
    test(f"60 MW era, spread profile hl {hl}, c 5 cap 60", "spread", hl, 5, 60, *E60)
for hl in (5, 10, 20, 40):
    test(f"180 MW era, spread profile hl {hl}, c 10 cap 180", "spread", hl, 10, 180, *E180)
for hl in (5, 10, 20):
    test(f"180 MW era, resid profile hl {hl}, c 10 cap 180", "resid", hl, 10, 180, *E180)
import hour_block as HB
s, g, _ = HB.hour_signal()
test("180 MW era, 0.5 static fade + 0.5 spread hl 10", "spread", 10, 10, 180, *E180, static=s)
test("180 MW era, 0.5 static fade + 0.5 spread hl 20", "spread", 20, 10, 180, *E180, static=s)
test("180 MW era, static fade only", "spread", 10, 20, 180, *E180, static=2 * s - 0)  # placeholder mix: evaluated below
