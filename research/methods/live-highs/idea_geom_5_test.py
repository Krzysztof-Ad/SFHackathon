"""Idea geom_5: volatility-scaled ladder span from the trailing absolute spread.

rule_book cannot take per-hour spans (buy[1] * L would broadcast wrongly), so the ladder is rebuilt here
with the same structure: center = fair + k*clip(s_blend); rung offsets = buffer + span_h * L; midday
sell rungs (hours 10..15) kept as in the live rule.
"""
import numpy as np

from quick import G, LIVE, _hours, center, grade, live_book
from harness import NATIVE_OFFSETS
from harness2 import L


def ratio(lo, hi):
    """Per-hour span multiplier: trailing 7-day |spread| (G.absspread_7d) over its median, clipped to [lo, hi]."""
    a = G.absspread_7d.fillna(G.absspread_7d.median()).to_numpy()
    return np.clip(a / np.median(a), lo, hi)


def vol_book(scale, r, scale_buffer=False):
    """Live ladder with per-hour span = base_span * r (and buffer = 4.5 * r if scale_buffer)."""
    base_span = 14.0 if scale == 1.0 else 18.0
    c = center(scale)
    n = len(c)
    mw = (_hours.cap.to_numpy() / 10.0 * scale)[:, None]
    span = base_span * r
    buf = 4.5 * r if scale_buffer else np.full(n, 4.5)
    offs = buf[:, None] + span[:, None] * L[None, :]
    bid = c[:, None] - offs
    ask = c[:, None] + offs
    bv = np.broadcast_to(mw, (n, 10)).copy()
    sv = bv.copy()
    hr = _hours.index.hour.to_numpy()
    m = (hr >= 10) & (hr <= 15)
    outer = NATIVE_OFFSETS[NATIVE_OFFSETS >= 18.0]
    ask[m] = 1e6
    sv[m] = 0.0
    ask[np.ix_(m, range(len(outer)))] = c[m, None] + outer[None, :]
    sv[np.ix_(m, range(len(outer)))] = 10.0 * mw[m] / len(outer)
    return bid, bv, ask, sv


# Sanity: with r = 1 and no buffer scaling the rebuilt ladder must equal the live book.
for _sc in (1.0, 3.0):
    _mine = vol_book(_sc, np.ones(len(_hours)))
    _live = live_book(_sc)
    assert all(np.allclose(np.asarray(a, float), np.asarray(b, float)) for a, b in zip(_mine, _live)), _sc

R_BASE = ratio(0.7, 1.5)
R_NARROW = ratio(0.85, 1.25)

grade("geom5: vol-scaled span base", lambda sc: vol_book(sc, R_BASE))
grade("geom5: vol-scaled span + buffer", lambda sc: vol_book(sc, R_BASE, scale_buffer=True))
grade("geom5: vol-scaled span clip 0.85-1.25", lambda sc: vol_book(sc, R_NARROW))
