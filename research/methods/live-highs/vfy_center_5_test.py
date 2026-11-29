import numpy as np, pandas as pd
import quick
from quick import G, make_book, grade, live_book, _hours, _residual
from harness import evaluate, FEEDBACK

day = _hours.index.normalize()
def lagnet_from(scale):
    res = evaluate(_hours, _residual, live_book(scale), feedback=FEEDBACK, native_scale=scale)
    dm = (res.net / (_hours.cap * scale)).groupby(day).mean()
    return dm.reindex(day - pd.Timedelta(days=1)).to_numpy()
NATIVE = G.net_lag_day.to_numpy()
SIM = {1.0: lagnet_from(1.0), 3.0: lagnet_from(3.0)}
n0 = np.nan_to_num(NATIVE, nan=0.0)
print("native n active frac", (np.abs(n0) > 0.3).mean(), "corr native vs sim60", np.corrcoef(n0, np.nan_to_num(SIM[1.0]))[0,1],
      "sim180", np.corrcoef(n0, np.nan_to_num(SIM[3.0]))[0,1], "corr n vs x_lag_day", np.corrcoef(n0, np.nan_to_num(G.x_lag_day.to_numpy()))[0,1], flush=True)

def mk(c, thr=0.3, src="native"):
    def book(sc):
        n = np.nan_to_num(NATIVE if src == "native" else SIM[sc], nan=0.0)
        shift = -c * np.sign(n) * np.maximum(np.abs(n) - thr, 0) / (1 - thr)
        return make_book(sc, center_shift=shift)
    return book
for c in (-4, -2, -3, -6, -8):
    grade(f"vfy5 c={c}", mk(c), save=False)
for thr in (0.2, 0.4):
    grade(f"vfy5 c=-4 thr={thr}", mk(-4, thr), save=False)
grade("vfy5 c=-4 sim-lag-net", mk(-4, src="sim"), save=False)
grade("vfy5 c=-4 sim thr0.0", mk(-4, 0.0, src="sim"), save=False)
