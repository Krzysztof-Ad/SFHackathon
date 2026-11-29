import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
import profile_momentum as PM
R, day, FB = PM.R, PM.day, PM.FB
E180 = PM.E180
def test(label, hl, lag, c, cap, shrink_small=0.0):
    wide = R["dev_resid"].groupby([day, R.index.hour]).mean().unstack()
    cal = pd.date_range(wide.index.min(), wide.index.max(), freq="D")
    prof = wide.reindex(cal).ewm(halflife=hl, min_periods=7, ignore_na=True).mean().shift(lag).stack()
    p = prof.reindex(list(zip(day, R.index.hour))).to_numpy()
    m = (R.index >= E180[0]) & np.isfinite(p)
    net = np.clip(c * p[m], -cap, cap); net = np.where(np.abs(p[m]) < shrink_small, 0.0, net)
    pnl = pd.Series(net * (R.spread[m].to_numpy() - FB * net), index=R.index[m]).groupby(day[m]).sum()
    q = [x.sum() / 1e3 for x in np.array_split(pnl, 4)]
    print(f"{label:40} {len(pnl)} days total {pnl.sum()/1e3:>+7,.0f}k per day {pnl.mean()/1e3:>+5.1f}k t {pnl.mean() / (pnl.std(ddof=1) / np.sqrt(len(pnl))):+.2f} quarters {' '.join(f'{v:+.0f}' for v in q)} "
          f"worst {pnl.min()/1e3:+.0f}k last20 {pnl.iloc[-20:].sum()/1e3:+.0f}k |net| {np.abs(net).mean():.0f} MW", flush=True)
for lag in (2, 5, 9, 14):
    test(f"hl 10 lag {lag} c 10 cap 180", 10, lag, 10, 180)
for c, cap in ((5, 180), (15, 180), (20, 180), (30, 180), (10, 120), (15, 150)):
    test(f"hl 10 lag 5 c {c} cap {cap}", 10, 5, c, cap)
test("hl 15 lag 5 c 15 cap 180", 15, 5, 15, 180)
test("hl 10 lag 5 c 15 cap 180, drop |p|<3", 10, 5, 15, 180, shrink_small=3.0)
