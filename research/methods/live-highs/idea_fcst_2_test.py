"""Idea: tanh soft saturation of the live spread forecast instead of the hard clip.

Variant: s2 = c * tanh(s_blend / c), with the hard clip disabled (clip=1e9).
Tested c = 15 (base), 10 and 25. Only G.s_blend is used for the decision.
"""
from quick import G, grade, make_book
import numpy as np


def tanh_book(c):
    """Return a book function that replaces s_blend with c*tanh(s_blend/c) and removes the hard clip."""
    s = G.s_blend.to_numpy()
    s2 = c * np.tanh(s / c)

    def book(scale):
        return make_book(scale, s=s2, clip=1e9)

    return book


grade("fcst2: tanh c=15", tanh_book(15.0))
grade("fcst2: tanh c=10", tanh_book(10.0))
grade("fcst2: tanh c=25", tanh_book(25.0))
