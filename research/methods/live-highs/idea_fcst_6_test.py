"""Idea fcst6: adjacent-hour smoothing of s_blend (3-tap within each delivery day).

Each variant replaces s_blend with w*prev + (1-2w)*s + w*next, where prev/next are the
neighbouring hours of the same UTC day (edge hours fall back to themselves).
Variants: w=0.25 (base), w=0.15, w=0.33 (equal 3-hour mean). Only G columns are used.
"""
from quick import G, grade, make_book
import numpy as np

_day = G.index.normalize()


def smoothed(w):
    s = G.s_blend
    prv = s.groupby(_day).shift(1).fillna(s)
    nxt = s.groupby(_day).shift(-1).fillna(s)
    return (w * prv + (1 - 2 * w) * s + w * nxt).to_numpy()


def make_variant(w):
    s2 = smoothed(w)

    def book(scale):
        return make_book(scale, s=s2)

    return book


if __name__ == "__main__":
    grade("fcst6: smooth w=0.25", make_variant(0.25))
    grade("fcst6: smooth w=0.15", make_variant(0.15))
    grade("fcst6: smooth w=0.33", make_variant(0.33))
