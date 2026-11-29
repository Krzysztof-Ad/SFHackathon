"""Idea regime_5: apply the midday deep-sell rule only on sunny hours (solar gate on slev).

Midday hours (UTC 10..15 inclusive, as in rule_book) keep the live midday sell ladder only where
slev >= T; elsewhere the sell side reverts to the normal live ladder (midday=None). Buys unchanged.
Variants: base T = median of slev over midday rows; alt A T = 0.3 quantile; alt B T = 0.7 quantile.
"""
from quick import G, live_book, make_book, grade
import numpy as np

HOUR = G.hour.to_numpy()
MID = (HOUR >= 10) & (HOUR <= 15)
SLEV = G.slev.fillna(G.slev.median()).to_numpy(float)
T_BASE = float(np.nanmedian(SLEV[MID]))
T_A = float(np.nanquantile(SLEV[MID], 0.3))
T_B = float(np.nanquantile(SLEV[MID], 0.7))


def make_gated(T):
    """Return a book function that keeps the midday sell rule only where slev >= T on midday rows."""
    def book(scale):
        bid, bv, ask, sv = live_book(scale)
        alt = make_book(scale, midday=None)
        g = (SLEV >= T) | ~MID
        ask = ask.copy()
        sv = sv.copy()
        ask[~g] = alt[2][~g]
        sv[~g] = alt[3][~g]
        return bid, bv, ask, sv
    return book


grade("regime5: base T=median", make_gated(T_BASE))
grade("regime5: alt A T=q30", make_gated(T_A))
grade("regime5: alt B T=q70", make_gated(T_B))
