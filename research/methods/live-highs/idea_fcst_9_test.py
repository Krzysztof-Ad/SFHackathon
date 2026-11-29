"""Idea 9: confirm the live spread forecast with yesterday's morning realised spread sign.

agree = sign(s_blend) * sign(spread_morn_lag); s2 = s_blend * (1 + a * agree).
Only G columns are read for decisions. Three variants: a = 0.3 (base), 0.15, 0.5.
"""
from quick import G, grade, make_book
import numpy as np

SB = G.s_blend.to_numpy(dtype=float)
ML = G.spread_morn_lag.fillna(0).to_numpy(dtype=float)
AGREE = np.sign(SB) * np.sign(ML)


def confirmed_book(a):
    """Return a book(scale) function whose forecast is s_blend scaled up when yesterday's morning spread sign agrees."""
    s2 = SB * (1 + a * AGREE)

    def book(scale):
        return make_book(scale, s=s2)

    return book


for a, label in [(0.3, "fcst9: confirm a=0.3"), (0.15, "fcst9: confirm a=0.15"), (0.5, "fcst9: confirm a=0.5")]:
    grade(label, confirmed_book(a))
