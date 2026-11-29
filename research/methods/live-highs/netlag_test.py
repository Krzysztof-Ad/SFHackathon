"""Lean with yesterday's own net position: center += c * (yesterday's mean net MW / cap). Uses the live rule's
own simulated position (iterated so that yesterday's position already includes the shift)."""
import numpy as np, pandas as pd
import quick
from quick import G, make_book, grade
from harness import evaluate

hours, residual = quick._hours, quick._residual
day = G.index.normalize()


def lagged_net(scale, c, passes=3):
    shift = np.zeros(len(G))
    for _ in range(passes):
        res = evaluate(hours, residual, make_book(scale, center_shift=shift), native_scale=scale)
        n = (res.net / (hours.cap * scale)).groupby(day).mean()
        shift = c * n.reindex(day - pd.Timedelta(days=1)).fillna(0.0).to_numpy()
    return shift


for c in (2.0, 4.0, 6.0, 8.0):
    shifts = {sc: lagged_net(sc, c) for sc in (1.0, 3.0)}
    grade(f"net lag c={c}", lambda sc: make_book(sc, center_shift=shifts[sc]), save=False)
shifts = {sc: lagged_net(sc, 4.0, passes=1) for sc in (1.0, 3.0)}
grade("net lag c=4 single pass", lambda sc: make_book(sc, center_shift=shifts[sc]), save=False)
