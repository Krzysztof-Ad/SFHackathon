"""Idea geom_7: asymmetric buffers by thermal utilisation.

In high-utilisation hours (scarce), upward surprises dominate: buys stay close, sells back off.
In low-utilisation hours (slack), the buffers flip. Only G columns are read for decisions.
Variant (x, y): bid rungs move by +x in high-util hours and -y in low-util hours;
ask rungs move by +y in high-util hours and -x in low-util hours. Base (1.5, 3.0).
"""
from quick import G, live_book, grade
import numpy as np

u = G.util.to_numpy(dtype=float)


def make_variant(x, y, q_hi, q_lo):
    """Return a book function that applies the utilisation-tilted buffers to the live book.

    x, y are EUR/MWh shifts for the two sides; q_hi / q_lo are the util quantiles that
    define the scarce and slack hour sets. Midday sell rungs (hours 10..15) are left alone.
    """
    hi = u > np.nanquantile(u, q_hi)
    lo = u < np.nanquantile(u, q_lo)
    midday = np.isin(G.hour.to_numpy(), range(10, 16))

    def book(scale):
        bid, bv, ask, sv = live_book(scale)
        bid = bid.copy()
        ask = ask.copy()
        hi2 = hi[:, None]
        lo2 = lo[:, None]
        sell_ok = (ask < 1e5) & ~midday[:, None]
        bid[hi2 & np.ones_like(bid, bool)] += x
        ask[hi2 & sell_ok] += y
        bid[lo2 & np.ones_like(bid, bool)] -= y
        ask[lo2 & sell_ok] -= x
        return bid, bv, ask, sv

    return book


grade("geom7: base (1.5,3.0) q.67/.33", make_variant(1.5, 3.0, 0.67, 0.33))
grade("geom7: altA (3.0,5.0) q.67/.33", make_variant(3.0, 5.0, 0.67, 0.33))
grade("geom7: altB (2.0,4.0) q.80/.20", make_variant(2.0, 4.0, 0.80, 0.20))
