"""Regime idea: shrink both sides' MW on calm days, scaled by the 7-day absolute spread.

f = clip(absspread_7d / (q * median), fmin, 1.0) per delivery hour; bv and sv are multiplied by f,
limits unchanged, so the cap and rung count still hold. Only G columns are used for the decision.
"""
from quick import G, grade, live_book
import numpy as np

_a = G.absspread_7d.fillna(G.absspread_7d.median()).to_numpy(dtype=float)
_m = np.nanmedian(_a)


def make_regime_book(q, fmin):
    """Return a book_fn(scale) with live MW scaled per hour by clip(absspread / (q*median), fmin, 1)."""
    f = np.clip(_a / (q * _m), fmin, 1.0)

    def book(scale):
        # live_book returns fresh arrays; the multiply below returns new arrays too.
        bid, bv, ask, sv = live_book(scale)
        bv = bv * f[:, None]
        sv = sv * f[:, None]
        return bid, bv, ask, sv

    return book


grade("regime1: base q=1.0 fmin=0.5", make_regime_book(1.0, 0.5))
grade("regime1: alt A q=0.8 fmin=0.6", make_regime_book(0.8, 0.6))
grade("regime1: alt B q=1.2 fmin=0.3", make_regime_book(1.2, 0.3))
