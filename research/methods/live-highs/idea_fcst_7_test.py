"""Winter tilt damping: scale the spread forecast by a factor in Dec-Feb, keep the live rule elsewhere.

Variants: winter factor 0.5 (base), 0.0 and 0.75. Only G columns are read for decisions.
"""
from quick import G, make_book, grade
import numpy as np


def winter_book(factor):
    """Return a book function that multiplies s_blend by `factor` in Dec, Jan and Feb."""
    mo = G.month.to_numpy()
    m = np.where(np.isin(mo, [12, 1, 2]), factor, 1.0)
    s2 = np.nan_to_num(G.s_blend.to_numpy(), nan=0.0) * m

    def book(scale):
        return make_book(scale, s=s2)

    return book


grade("fcst7: winter tilt factor 0.5 (base)", winter_book(0.5))
grade("fcst7: winter tilt factor 0.0", winter_book(0.0))
grade("fcst7: winter tilt factor 0.75", winter_book(0.75))
