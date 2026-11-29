"""Idea geom_9: low/negative fair regime. When fair < threshold, shift buy rungs up by a
buffer cut (buy shift) and widen the sell ladder 1.5x around the center (midday hours kept as live).
Only G columns are used for decisions (fair, hour, center). Three variants: base, Alt A, Alt B."""
import numpy as np
from quick import G, live_book, center, grade


def make_variant(threshold, buy_shift, sell_widen=1.5):
    def book(scale):
        bid, bv, ask, sv = live_book(scale)
        bid = np.array(bid, float)
        ask = np.array(ask, float)
        bv = np.array(bv, float)
        sv = np.array(sv, float)
        f = G.fair.to_numpy()
        m = f < threshold
        midday = ((G.hour.to_numpy() >= 10) & (G.hour.to_numpy() <= 15))
        c = center(scale)
        # Buy side: raise limits in the low-fair regime (buffer 4.5 -> 4.5 - buy_shift).
        bid[m] += buy_shift
        # Sell side: widen the ladder 50% around the center, except midday hours.
        sell_rows = m & ~midday
        ask[sell_rows] = c[sell_rows, None] + (ask[sell_rows] - c[sell_rows, None]) * sell_widen
        return bid, bv, ask, sv
    return book


grade("geom9: base thr15 buyshift2.5 widen1.5", make_variant(15.0, 2.5))
grade("geom9: altA thr5 buyshift2.5 widen1.5", make_variant(5.0, 2.5))
grade("geom9: altB thr25 buyshift4.0 widen1.5", make_variant(25.0, 4.0))
