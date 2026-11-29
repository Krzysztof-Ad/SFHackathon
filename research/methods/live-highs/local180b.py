"""Local-only test of two structural fixes at 180 MW: a crowd-adjusted hour profile and a smaller effective cap."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
import local180 as B
from harness import NATIVE_OFFSETS
from harness2 import L

H = B.H
hr = H.index.hour.to_numpy()
# Change of the non-physical residual by hour from the late 60 MW era to the 180 MW era, demeaned (EUR/MWh).
DIFF = np.array([-8, -12, -10, -7, -10, -12, -1, 2, -1, -17, -20, -23, -27, -22, -17, -8, -7, -2, 0, -6, -14, -13, -13, -8], float)
PROFILE = DIFF - DIFF.mean()


def pnl(center, eff_cap=180.0, span=18.0, midday=True, n_rungs=10):
    """Fixed-price P&L per day: `eff_cap` MW per side spread over n_rungs at 4.5 + span*L; the rest is parked unfilled."""
    off = 4.5 + span * np.linspace(0, 1, n_rungs) ** 1.35
    x = (H.da - center).to_numpy()[:, None]
    rung = eff_cap / n_rungs
    buy = ((-x) > off[None, :]).sum(1) * rung
    sell = (x > off[None, :]).sum(1) * rung
    if midday:
        outer = NATIVE_OFFSETS[NATIVE_OFFSETS >= 18]
        m = (hr >= 10) & (hr <= 15)
        sell = np.where(m, (x > outer[None, :]).sum(1) * eff_cap / len(outer), sell)
    net = buy - sell
    return pd.Series(net * H.spread.to_numpy(), index=H.index).groupby(H.day).sum(), np.abs(net).mean()


live, _ = pnl(H.center)
print(f"{H.day.nunique()} days; live (approx) {live.sum()/1e3:+,.0f}k")
def show(label, d, a):
    diff = d - live; t = diff.mean() / (diff.std(ddof=1) / np.sqrt(len(diff))) if diff.std() > 0 else 0
    half = len(d) // 2
    print(f"{label:44} total {d.sum()/1e3:>+7,.0f}k vs live {diff.sum()/1e3:>+6,.0f}k t {t:+.2f} halves {diff.iloc[:half].sum()/1e3:+.0f}/{diff.iloc[half:].sum()/1e3:+.0f} worst day {d.min()/1e3:+.0f}k |net| {a:.0f} MW ex2worst {(d.sum() - d.nsmallest(2).sum())/1e3:+,.0f}k")
show("live", *pnl(H.center))
for lam in (0.5, 0.75, 1.0):
    show(f"hour profile x{lam}", *pnl(H.center + lam * PROFILE[hr]))
for cap in (150.0, 120.0, 90.0, 60.0):
    show(f"effective cap {cap:.0f}", *pnl(H.center, eff_cap=cap))
    show(f"effective cap {cap:.0f} + profile x0.75", *pnl(H.center + 0.75 * PROFILE[hr], eff_cap=cap))
show("cap 120, span 12 + profile x0.75", *pnl(H.center + 0.75 * PROFILE[hr], eff_cap=120.0, span=12.0))
show("cap 120, span 24 + profile x0.75", *pnl(H.center + 0.75 * PROFILE[hr], eff_cap=120.0, span=24.0))
show("profile x0.75, no midday sell rule", *pnl(H.center + 0.75 * PROFILE[hr], midday=False))
show("no tilt + profile x0.75 (center-tilt)", *pnl(H.center - H.tilt + 0.75 * PROFILE[hr]))
show("level -5 + profile x0.75", *pnl(H.center - 5 + 0.75 * PROFILE[hr]))
show("level +5 + profile x0.75", *pnl(H.center + 5 + 0.75 * PROFILE[hr]))
