"""Idea fcst_5: shrink or amplify the intraday shape of s_blend around its day mean.

Variants: a=0.5 (base), a=0.0 (flat day tilt), a=1.5 (amplified intraday shape).
"""
from quick import G, live_book, make_book, grade
import numpy as np

day = G.index.normalize()
s = G.s_blend
m = s.groupby(day).transform("mean").to_numpy()
s_arr = s.to_numpy()
s_arr = np.where(np.isnan(s_arr), 0.0, s_arr)
m = np.where(np.isnan(m), 0.0, m)


def make_variant(a):
    s2 = m + a * (s_arr - m)

    def book(scale):
        return make_book(scale, s=s2)
    return book


for a, label in [(0.5, "fcst5: a=0.5 shrink (base)"), (0.0, "fcst5: a=0.0 flat day tilt"), (1.5, "fcst5: a=1.5 amplify")]:
    grade(label, make_variant(a))
