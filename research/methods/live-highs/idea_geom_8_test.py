"""Idea geom_8: trim MW in low-signal hours (|s_blend| small) at the live rule.

m = per-hour multiplier on both sides' MW. Base: clip(0.5 + 0.05|s|, 0.5, 1).
Alt A: base applied only at scale 3 (m = 1 at scale 1).
Alt B: floor 0.7, m = clip(0.7 + 0.03|s|, 0.7, 1).
m <= 1 keeps per-hour MW within cap*scale; m > 0 keeps the rung count unchanged.
"""
import numpy as np

from quick import G, grade, live_book

s_abs = np.nan_to_num(np.abs(G.s_blend.to_numpy().astype(float)), nan=0.0)


def base_m():
    return np.clip(0.5 + 0.05 * s_abs, 0.5, 1.0)[:, None]


def alt_b_m():
    return np.clip(0.7 + 0.03 * s_abs, 0.7, 1.0)[:, None]


def make_fn(mult_fn, only_scale3=False):
    def book(scale):
        bid, bv, ask, sv = live_book(scale)
        bid, bv, ask, sv = (np.asarray(a, float).copy() for a in (bid, bv, ask, sv))
        if only_scale3 and scale == 1.0:
            return bid, bv, ask, sv
        m = mult_fn()
        bv = bv * m
        sv = sv * m
        return bid, bv, ask, sv
    return book


if __name__ == "__main__":
    grade("geom8: base 0.5+0.05|s|", make_fn(base_m))
    grade("geom8: A scale3 only", make_fn(base_m, only_scale3=True))
    grade("geom8: B floor 0.7", make_fn(alt_b_m))
