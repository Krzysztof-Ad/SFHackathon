"""Idea regime_7: trailing-spread regime. Thin the side that fights a persistent realised spread.

r = trailing 7-day mean of (settlement - clearing), ending D-2 (G.spread_7d). When r > T the sell MW is scaled
by f (selling into a positive-spread regime); when r < -T the buy MW is scaled by f. Rung limits are unchanged.
Variants: base (spread_7d, T=3, f=0.5), alt A (spread_7d, T=5, f=0.3), alt B (spread_d2, T=5, f=0.5).
"""
from quick import G, live_book, grade
import numpy as np


def make_regime(col, T, f):
    def book(scale):
        bid, bv, ask, sv = live_book(scale)
        r = G[col].fillna(0).to_numpy()
        bv = bv.copy()
        sv = sv.copy()
        sv[r > T] *= f
        bv[r < -T] *= f
        return bid, bv, ask, sv
    return book


grade("regime7: base spread_7d T=3 f=0.5", make_regime("spread_7d", 3.0, 0.5))
grade("regime7: altA spread_7d T=5 f=0.3", make_regime("spread_7d", 5.0, 0.3))
grade("regime7: altB spread_d2 T=5 f=0.5", make_regime("spread_d2", 5.0, 0.5))
