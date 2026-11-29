"""Hour-level variants of the lean: yesterday's same-hour net, and a mix with the day mean."""
import numpy as np, pandas as pd
import quick
from quick import G, make_book, grade
from harness import evaluate

hours, residual = quick._hours, quick._residual
day = G.index.normalize()


def shifts(scale, c_day, c_hour, passes=2):
    shift = np.zeros(len(G))
    for _ in range(passes):
        res = evaluate(hours, residual, make_book(scale, center_shift=shift), native_scale=scale)
        frac = res.net / (hours.cap * scale)
        n_day = frac.groupby(day).mean().reindex(day - pd.Timedelta(days=1)).fillna(0.0).to_numpy()
        n_hour = frac.reindex(G.index - pd.Timedelta(hours=24)).fillna(0.0).to_numpy()
        shift = c_day * n_day + c_hour * n_hour
    return shift


for cd, ch in ((5, 0), (0, 5), (3, 3), (5, 3), (0, 8)):
    s = {sc: shifts(sc, cd, ch) for sc in (1.0, 3.0)}
    grade(f"lean day {cd} hour {ch}", lambda sc: make_book(sc, center_shift=s[sc]), save=False)
