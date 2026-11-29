"""Combined effect of the shape shrink and the yesterday-net lean on top of the tilt rule (iterated position)."""
import numpy as np, pandas as pd
import quick
from quick import G, make_book, grade
from harness import evaluate

hours, residual = quick._hours, quick._residual
day = G.index.normalize()
shape = np.clip(-0.075 * (G.fair - G.fair.groupby(day).transform("mean")).to_numpy(), -10, 10)


def lean(scale, c, base_shift, passes=3):
    shift = base_shift.copy()
    for _ in range(passes):
        res = evaluate(hours, residual, make_book(scale, center_shift=shift), native_scale=scale)
        n = (res.net / (hours.cap * scale)).groupby(day).mean()
        shift = base_shift + c * n.reindex(day - pd.Timedelta(days=1)).fillna(0.0).to_numpy()
    return shift


grade("shape .075", lambda sc: make_book(sc, center_shift=shape), save=False)
for c in (5.0, 8.0):
    s = {sc: lean(sc, c, shape) for sc in (1.0, 3.0)}
    grade(f"shape .075 + lean {c:g} (LIVE if 5)", lambda sc: make_book(sc, center_shift=s[sc]), save=False)
