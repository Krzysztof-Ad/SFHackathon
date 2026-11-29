"""Idea regime_9: weekends and holidays get a wider ladder span and smaller size.

Rows with e = weekend or holiday use span_h = base * (1 + w * e) and MW scaled by f.
Built per hour by mixing the live-rule book (narrow) with a book rebuilt at the wider span,
so every other hour is exactly the live rule.
"""
import numpy as np
import pandas as pd

from quick import G, LIVE, grade, make_book

HOLIDAYS = pd.to_datetime([
    "2025-12-24", "2025-12-25", "2025-12-26", "2026-01-01", "2026-04-03", "2026-04-06",
    "2026-05-01", "2026-05-08", "2026-07-05", "2026-07-06", "2026-09-28", "2026-10-28", "2026-11-17",
])
DAYS = G.index.normalize()
E = (G.dow.to_numpy() >= 5) | DAYS.isin(HOLIDAYS)


def regime_book(scale, w, f):
    """Live rule with span scaled by (1 + w) and MW scaled by f on weekend/holiday hours. Returns bid, bv, ask, sv."""
    span = LIVE[scale]["span"]
    narrow = make_book(scale)
    wide = make_book(scale, span_buy=span * (1 + w), span_sell=span * (1 + w))
    bid0, bv0, ask0, sv0 = (np.asarray(a, float).copy() for a in narrow)
    bid1, bv1, ask1, sv1 = (np.asarray(a, float).copy() for a in wide)
    m = E[:, None]
    bid = np.where(m, bid1, bid0)
    ask = np.where(m, ask1, ask0)
    bv = np.where(m, bv1 * f, bv0)
    sv = np.where(m, sv1 * f, sv0)
    return bid, bv, ask, sv


def base_book(scale):
    return regime_book(scale, 0.3, 0.8)


def alt_a_book(scale):
    return regime_book(scale, 0.0, 0.6)


def alt_b_book(scale):
    return regime_book(scale, 0.5, 1.0)


if __name__ == "__main__":
    print("weekend/holiday hours:", int(E.sum()), "of", len(E))
    grade("regime9: base w0.3 f0.8", base_book)
    grade("regime9: altA w0 f0.6", alt_a_book)
    grade("regime9: altB w0.5 f1.0", alt_b_book)
