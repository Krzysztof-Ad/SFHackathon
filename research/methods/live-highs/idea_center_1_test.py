"""Idea center_1: clamp the ladder center into a band around yesterday's same-hour clearing.

c = live center; a = G.da_lag_hour (NaN -> c, so no clamp); c2 = clip(c, a-B, a+B).
Only gate-visible columns are used. Variants: B = 35 (base), 20, 55.
"""
import numpy as np
from quick import G, center, grade, make_book


def _band_shift(scale, B):
    c = np.asarray(center(scale), dtype=float)
    a = G.da_lag_hour.to_numpy(dtype=float)
    a = np.where(np.isnan(a), c, a)
    c2 = np.clip(c, a - B, a + B)
    binding = np.mean(c2 != c)
    print(f"  B={B}: scale={scale} binding share={binding:.3f}")
    return c2 - c


def make_variant(B):
    def book(scale):
        return make_book(scale, center_shift=_band_shift(scale, B))
    return book


for B in (35.0, 20.0, 55.0):
    grade(f"center1: band B={B:g}", make_variant(B))
