"""Local fixed-price book test of the within-day crowd-fade tilt on 180 MW days (walk-forward signal).

Position per hour comes from a ladder around center = V3 fair + k * clip(s, +-c); settlement is moved against
the change in our net position (0.0179 EUR/MWh per MW) relative to what we actually held.
"""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
import local180 as B
from harness import NATIVE_OFFSETS

H = B.H.copy()
P = pd.read_pickle("crowd_fade_wf.pkl")
H = H.join(P[["crowd_hours", "crowd_solar_dis"]], how="inner")
hr = H.index.hour.to_numpy()
FB = 0.0179
print(f"{H.day.nunique()} walk-forward 180 MW days ({H.day.min()}..{H.day.max()}); actual P&L on them {(H.net * H.spread).sum()/1e3:+,.0f}k")


def run(label, s, k, clip, cap, span, midday=False, n=9):
    center = H.fair.to_numpy() + k * np.clip(s, -clip, clip)
    off = 4.5 + span * np.linspace(0, 1, n) ** 1.35
    x = (H.da.to_numpy() - center)[:, None]
    buy = ((-x) > off[None, :]).sum(1) * cap / n
    sell = (x > off[None, :]).sum(1) * cap / n
    if midday:
        outer = NATIVE_OFFSETS[NATIVE_OFFSETS >= 18]; m = (hr >= 10) & (hr <= 15)
        sell = np.where(m, (x > outer[None, :]).sum(1) * cap / len(outer), sell)
    net = buy - sell
    pnl = net * (H.spread.to_numpy() - FB * (net - H.net.to_numpy()))
    d = pd.Series(pnl, index=H.index).groupby(H.day).sum()
    t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
    h = len(d) // 2
    daynet = pd.Series(net, index=H.index).groupby(H.day).mean()
    print(f"{label:46} total {d.sum()/1e3:>+7,.0f}k per day {d.mean()/1e3:>+5.1f}k t {t:+.2f} halves {d.iloc[:h].sum()/1e3:+.0f}/{d.iloc[h:].sum()/1e3:+.0f} worst {d.min()/1e3:+.0f}k "
          f"pos days {(d > 0).mean():.2f} |net| {np.abs(net).mean():.0f} MW day-mean net {daynet.abs().mean():.0f} MW", flush=True)


z = np.zeros(len(H))
run("no tilt, 36 MW, span 18 (LIVE NOW)", z, 0, 1, 36.0, 18.0, midday=True)
run("no tilt, 180 MW, span 18", z, 0, 1, 180.0, 18.0, midday=True)
s1 = H.crowd_hours.to_numpy(); s2 = (H.crowd_hours + H.crowd_solar_dis).to_numpy()
for k, clip in ((1, 20), (2, 15), (3, 15), (4, 15)):
    for cap in (60.0, 120.0, 180.0):
        run(f"fade hours k{k} c{clip} cap {cap:.0f} span 18", s1, k, clip, cap, 18.0)
run("fade hours k3 c15 cap 120 span 10", s1, 3, 15, 120.0, 10.0)
run("fade hours k3 c15 cap 120 span 30", s1, 3, 15, 120.0, 30.0)
run("fade hours+solar k3 c15 cap 120 span 18", s2, 3, 15, 120.0, 18.0)
run("fade hours+solar k2 c15 cap 120 span 18", s2, 2, 15, 120.0, 18.0)
run("REVERSED sign k3 c15 cap 120 (placebo)", -s1, 3, 15, 120.0, 18.0)

print("\npure signal positions (no ladder): net = clip(c * s, +-cap)")
def pure(label, s, c, cap, thr=0.0):
    net = np.clip(c * s, -cap, cap) * (np.abs(s) > thr)
    pnl = net * (H.spread.to_numpy() - FB * (net - H.net.to_numpy()))
    d = pd.Series(pnl, index=H.index).groupby(H.day).sum(); t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d))); h = len(d) // 2
    wk = d.groupby(np.arange(len(d)) // 7).sum()
    print(f"{label:40} total {d.sum()/1e3:>+7,.0f}k per day {d.mean()/1e3:>+5.1f}k t {t:+.2f} halves {d.iloc[:h].sum()/1e3:+.0f}/{d.iloc[h:].sum()/1e3:+.0f} worst {d.min()/1e3:+.0f}k pos days {(d > 0).mean():.2f} |net| {np.abs(net).mean():.0f} MW | by week " + " ".join(f"{v/1e3:+.0f}" for v in wk), flush=True)
for c in (5, 10, 17, 25):
    for cap in (60.0, 120.0, 180.0):
        pure(f"hours c={c} MW/EUR cap {cap:.0f}", s1, c, cap)
pure("hours+solar c=10 cap 120", s2, 10, 120.0)
pure("hours sign only (cap 60 everywhere)", np.sign(s1), 60, 60.0)
pure("hours c=10 cap 120, |s|>4 only", s1, 10, 120.0, thr=4.0)
print("\nwide ladders approximating the pure signal position")
for k, clip, cap, span in ((4, 15, 180.0, 45.0), (6, 12, 180.0, 60.0), (5, 15, 180.0, 60.0), (5, 15, 120.0, 45.0), (6, 12, 120.0, 60.0), (8, 10, 180.0, 80.0)):
    run(f"fade hours k{k} c{clip} cap {cap:.0f} span {span:.0f}", s1, k, clip, cap, span)
