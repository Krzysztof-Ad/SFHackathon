"""Idea wild_5: spread the day-level directional view thinly across all 24 hours.

s_new = w * (day mean of s_blend) + (1 - w) * s_blend, then the live rule with that forecast.
Variants: w = 0.5 (base), w = 1.0 (pure day-level tilt), w = 0.75 (with the best w, k is raised later).
"""
from quick import G, make_book, grade
import numpy as np

_day = G.index.normalize()
_sd = G.s_blend.groupby(_day).transform("mean").to_numpy()
_sb = G.s_blend.to_numpy()


def _s(w):
    """Blend the day-level mean of s_blend with the hourly s_blend (w = weight on the day-level mean)."""
    return w * _sd + (1.0 - w) * _sb


def book_w(w):
    """Return a book function for the given weight w, using the live k and clip per scale."""
    s_new = _s(w)
    return lambda scale: make_book(scale, s=s_new)


grade("wild5: w=0.5 base", book_w(0.5))
grade("wild5: w=1.0 pure day-level", book_w(1.0))
grade("wild5: w=0.75", book_w(0.75))
