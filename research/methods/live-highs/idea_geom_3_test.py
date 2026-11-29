"""Seasonal tilt: weaken the spread tilt (k * clip(s_blend)) in winter months.

Three variants, each graded against the live rule:
  base  : winter (Dec, Jan, Feb) multiplier 0.0
  alt_a : winter multiplier 0.5
  alt_b : multiplier 0.0 for Nov, Dec, Jan, Feb, Mar
Only G.month and G.s_blend are used for decisions.
"""
from quick import G, make_book, grade
import numpy as np

mon = G.month.to_numpy()
s_base = G.s_blend.to_numpy().copy()


def _book_with_weight(scale, w):
    """Live rule with s_blend multiplied by the per-hour weight w (the tilt is scaled, not the center)."""
    return make_book(scale, s=s_base * w)


def base_book(scale):
    """Winter months (12, 1, 2) get no spread tilt; all other months keep the live tilt."""
    w = np.where(np.isin(mon, [12, 1, 2]), 0.0, 1.0)
    return _book_with_weight(scale, w)


def alt_a_book(scale):
    """Winter months (12, 1, 2) get half the spread tilt."""
    w = np.where(np.isin(mon, [12, 1, 2]), 0.5, 1.0)
    return _book_with_weight(scale, w)


def alt_b_book(scale):
    """Months 11, 12, 1, 2, 3 get no spread tilt."""
    w = np.where(np.isin(mon, [11, 12, 1, 2, 3]), 0.0, 1.0)
    return _book_with_weight(scale, w)


if __name__ == "__main__":
    grade("geom3: base winter 0.0", base_book)
    grade("geom3: alt A winter 0.5", alt_a_book)
    grade("geom3: alt B Nov-Mar 0.0", alt_b_book)
