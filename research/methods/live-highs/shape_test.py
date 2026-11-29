"""Shrink V3's intraday price shape in the center, alone and with a yesterday-error fade (lag 1 and lag 2)."""
import numpy as np, pandas as pd
from quick import G, make_book, grade
day = G.index.normalize()
shape = (G.fair - G.fair.groupby(day).transform("mean")).to_numpy()
xd = G.x_lag_day.groupby(day).first()
x1 = G.x_lag_day.fillna(0).to_numpy()
x2 = xd.shift(1).reindex(day).fillna(0).to_numpy()  # approx lag 2 (previous available day)
for b in (0.05, 0.10, 0.15):
    grade(f"shape b={b}", lambda sc, b=b: make_book(sc, center_shift=np.clip(-b * shape, -10, 10)), save=False)
for c in (0.1, 0.2):
    grade(f"fade x lag1 c={c}", lambda sc, c=c: make_book(sc, center_shift=-c * np.clip(x1, -30, 30)), save=False)
    grade(f"fade x lag2 c={c}", lambda sc, c=c: make_book(sc, center_shift=-c * np.clip(x2, -30, 30)), save=False)
grade("shape .1 + fade lag2 .1", lambda sc: make_book(sc, center_shift=np.clip(-0.1 * shape, -10, 10) - 0.1 * np.clip(x2, -30, 30)), save=False)
