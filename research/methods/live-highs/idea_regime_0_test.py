"""Idea regime_0: per-hour buy/sell span scaled by trailing volatility regime (absspread_7d).

Outer rungs sit further out when the trailing 7-day mean absolute spread is large, and closer in when it is small.
Midday rows (5 sell rungs at fixed offsets) keep their sell side; the buy side follows the scaled span everywhere.
Variants: base (p=1.0, clip 0.7..1.4), alt A (p=0.5, clip 0.8..1.25), alt B (p=1.0, clip 0.5..2.0).
"""
from quick import G, live_book, center, grade
import numpy as np

L = np.linspace(0, 1, 10) ** 1.35


def make_regime(p, lo, hi):
    def book(scale):
        c = center(scale)
        bid, bv, ask, sv = live_book(scale)
        mid = (sv > 0).sum(1) == 5
        a = G.absspread_7d.fillna(G.absspread_7d.median()).to_numpy()
        m = np.nanmedian(a)
        base = 14.0 if scale == 1 else 18.0
        ratio = np.clip(a / m, lo, hi)
        span_h = base * ratio ** p
        bid = c[:, None] - (4.5 + span_h[:, None] * L)
        ask_new = c[:, None] + (4.5 + span_h[:, None] * L)
        ask = ask.copy()
        ask[~mid] = ask_new[~mid]
        return bid, bv, ask, sv
    return book


grade("regime0: base p=1.0 lo=0.7 hi=1.4", make_regime(1.0, 0.7, 1.4))
grade("regime0: altA p=0.5 lo=0.8 hi=1.25", make_regime(0.5, 0.8, 1.25))
grade("regime0: altB p=1.0 lo=0.5 hi=2.0", make_regime(1.0, 0.5, 2.0))
