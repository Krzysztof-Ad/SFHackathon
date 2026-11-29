"""Idea center_0: per-hour partial persistence of yesterday's same-hour clearing error.

Center shift = w * clip(x_lag_hour, -40, 40), where x_lag_hour = yesterday's (clearing - fair) in the same hour.
Variants: w = 0.25 (base), 0.12, 0.40, and base w with w set to 0 on Monday and Saturday.
"""
import numpy as np

from quick import G, live_book, make_book, grade  # noqa: F401

x = np.clip(np.nan_to_num(G.x_lag_hour.to_numpy(), nan=0.0), -40, 40)
dow = G.dow.to_numpy()


def _book_fn(w, weekday_mask=False):
    if weekday_mask:
        w_arr = np.where(np.isin(dow, [0, 5]), 0.0, w)
    else:
        w_arr = w

    def f(sc):
        return make_book(sc, center_shift=w_arr * x)

    return f


grade("center0: w=0.25 per-hour persistence (base)", _book_fn(0.25))
grade("center0: w=0.12 per-hour persistence", _book_fn(0.12))
grade("center0: w=0.40 per-hour persistence", _book_fn(0.40))
grade("center0: w=0.25, zero on Mon/Sat", _book_fn(0.25, weekday_mask=True))
