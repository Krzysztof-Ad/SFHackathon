"""Idea center_3: intraday shape anomaly (hour lag error minus day lag error) as a center shift.

Shift = w * clip(x_lag_hour - x_lag_day, -30, 30), NaN -> 0. Variants w = 0.3 (base), 0.15, 0.5.
Only gate-visible G columns are used.
"""
from quick import G, make_book, grade
import numpy as np


def shape_shift(w):
    xh = G.x_lag_hour.to_numpy()
    xd = G.x_lag_day.to_numpy()
    a = np.nan_to_num(xh - xd, nan=0.0)
    a = np.clip(a, -30, 30)
    return w * a


def make_fn(w):
    def book(sc):
        return make_book(sc, center_shift=shape_shift(w))
    return book


grade("center3: shape anomaly w=0.3 (base)", make_fn(0.3))
grade("center3: shape anomaly w=0.15", make_fn(0.15))
grade("center3: shape anomaly w=0.5", make_fn(0.5))
