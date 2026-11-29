"""Idea fcst_1: power transform of s_blend with preserved scale at |s|=10.

s2 = sign(s) * |s|^p * 10^(1-p). p=0.7 (concave, base), p=0.5 (more concave), p=1.4 (convex).
Only G.s_blend is used (gate-visible). NaNs are filled with 0 before transforming.
"""
import numpy as np
from quick import G, make_book, grade


def power_s(p):
    s = np.nan_to_num(G.s_blend.to_numpy().astype(float), nan=0.0)
    return np.sign(s) * np.abs(s) ** p * 10.0 ** (1 - p)


def make_fn(p):
    s2 = power_s(p)

    def book(scale):
        return make_book(scale, s=s2)

    return book


if __name__ == "__main__":
    for p in (0.7, 0.5, 1.4):
        grade(f"fcst1: p={p}", make_fn(p))
