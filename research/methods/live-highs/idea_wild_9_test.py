"""Ramp-hour ladders: widen rungs where the fair price gradient is steep (idea_wild_9).

Variants: a = 0.5 (base), 1.0, -0.5. The ladder spacing around the live center is scaled by
f = clip(1 + a*(grad - median)/10, 0.8, 1.5); MW per rung is unchanged. Only G columns are used.
"""
from quick import G, live_book, center, grade
import numpy as np


def ramp_book(a):
    def book(scale):
        bid, bv, ask, sv = live_book(scale)
        c = center(scale)[:, None]
        day = G.index.normalize()
        fair = G.fair
        grad = (fair.groupby(day).shift(-1) - fair.groupby(day).shift(1)).abs() / 2
        grad = grad.fillna(fair.groupby(day).diff().abs()).fillna(0).to_numpy()
        f = np.clip(1 + a * (grad - np.median(grad)) / 10.0, 0.8, 1.5)[:, None]
        bid = c - 4.5 - (c - bid - 4.5) * f
        m = ((G.hour >= 10) & (G.hour <= 15)).to_numpy()
        ask[~m] = c[~m] + 4.5 + (ask[~m] - c[~m] - 4.5) * f[~m]
        return bid, bv, ask, sv
    return book


grade("wild9: ramp widen a=0.5", ramp_book(0.5))
grade("wild9: ramp widen a=1.0", ramp_book(1.0))
grade("wild9: ramp narrow a=-0.5", ramp_book(-0.5))
