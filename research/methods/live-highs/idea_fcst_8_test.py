"""Asymmetric long versus short tilt strength.

Scale the live spread forecast differently by sign: positive forecasts get weight `up`, negative get `dn`.
Variants: (up, dn) = (1.2, 0.8) base, (0.8, 1.2), (1.0, 0.6). Only G columns are read for decisions.
NaN spread forecasts are set to 0 (neutral).
"""
from quick import G, make_book, grade
import numpy as np


def asym_book(up, dn):
    """Return a book function that rescales s_blend by sign: `up` if positive, `dn` if negative."""
    s = np.nan_to_num(G.s_blend.to_numpy(), nan=0.0)
    s2 = np.where(s > 0, up * s, dn * s)

    def book(scale):
        return make_book(scale, s=s2)

    return book


grade("fcst8: asym up1.2 dn0.8 (base)", asym_book(1.2, 0.8))
grade("fcst8: asym up0.8 dn1.2", asym_book(0.8, 1.2))
grade("fcst8: asym up1.0 dn0.6", asym_book(1.0, 0.6))
