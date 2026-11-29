"""Idea center_4: shrink negative or near-zero fair toward a floor.

Where V3 fair F < F0, shift the ladder center up by a*(F0 - F), capped at 25 EUR/MWh.
Uses only gate-visible G.fair. Three variants: (F0=0, a=0.5) base, (F0=0, a=0.3), (F0=10, a=0.5).
"""
import numpy as np

from quick import G, grade, make_book


def floor_shift(F0, a):
    f = np.nan_to_num(G.fair.to_numpy(dtype=float), nan=0.0)
    shift = np.where(f < F0, a * (F0 - f), 0.0)
    return np.minimum(shift, 25.0)


def variant(F0, a):
    shift = floor_shift(F0, a)

    def book(sc):
        return make_book(sc, center_shift=shift)

    return book


grade("center4: F0=0 a=0.5 (base)", variant(0.0, 0.5))
grade("center4: F0=0 a=0.3", variant(0.0, 0.3))
grade("center4: F0=10 a=0.5", variant(10.0, 0.5))
