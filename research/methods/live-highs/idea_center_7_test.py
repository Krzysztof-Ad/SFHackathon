"""Idea center_7: robust median-of-three center.

base = median(fair, yesterday same-hour clearing, fair + yesterday day error); shift = w * (base - fair),
clipped to +-20 EUR/MWh and added to the live center via make_book(center_shift=...).
Variants: w=1.0 (base), w=0.5, and a 0.5*(fair + da_lag_hour) middle leg at w=1.0.
"""
import numpy as np
from quick import G, live_book, make_book, center, grade


def _fill(x, f):
    """Replace NaN entries of x with the fair value f (neutral fallback)."""
    return np.where(np.isnan(x), f, x)


def _shift(w, mode):
    f = G.fair.to_numpy(float)
    a = _fill(G.da_lag_hour.to_numpy(float), f)
    b = _fill(f + G.x_lag_day.to_numpy(float), f)
    if mode == "avg":
        a = 0.5 * (f + a)
        legs = [f, a, b]
    else:
        legs = [f, a, b]
    base = np.median(np.stack(legs), axis=0)
    return np.nan_to_num(np.clip(w * (base - f), -20, 20), nan=0.0)


def book_base(scale):
    return make_book(scale, center_shift=_shift(1.0, "median"))


def book_half(scale):
    return make_book(scale, center_shift=_shift(0.5, "median"))


def book_avg(scale):
    return make_book(scale, center_shift=_shift(1.0, "avg"))


grade("center7: median-of-three w=1.0", book_base)
grade("center7: median-of-three w=0.5", book_half)
grade("center7: median w=1.0, middle leg 0.5*(fair+da_lag)", book_avg)
