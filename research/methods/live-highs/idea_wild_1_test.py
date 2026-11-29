"""Idea wild_1: sell ladder starts beyond yesterday's persistent bias; buys stay on the live rule.

For non-midday hours, every sell rung is shifted up by a * max(0, x_lag_day - (center - fair)),
where x_lag_day is yesterday's mean (clearing - fair). Midday rows (10..15 UTC) are unchanged.
Buy rungs are untouched. Variants: a = 0.5 (base), 0.3, 1.0.
"""
from quick import G, center, grade, live_book
import numpy as np

_MID = ((G.hour >= 10) & (G.hour <= 15)).to_numpy()
_XL = G.x_lag_day.fillna(0).to_numpy()


def make_wild(a):
    """Return a book function that shifts non-midday sell rungs by a * excess yesterday bias."""
    def book(scale):
        bid, bv, ask, sv = live_book(scale)
        bid, bv, ask, sv = (np.array(x, float, copy=True) for x in (bid, bv, ask, sv))
        c = center(scale)
        excess = np.maximum(0.0, _XL - (c - G.fair.to_numpy()))
        shift = a * excess
        shift = np.where(_MID, 0.0, shift)
        ask = ask + shift[:, None]
        return bid, bv, ask, sv
    return book


if __name__ == "__main__":
    grade("wild1: sell shift a=0.5 (base)", make_wild(0.5))
    grade("wild1: sell shift a=0.3", make_wild(0.3))
    grade("wild1: sell shift a=1.0", make_wild(1.0))
