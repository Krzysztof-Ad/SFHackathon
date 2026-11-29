# Idea regime_6: switch off (or halve) the s_blend center tilt in winter months.
# Decisions use only G columns (gate-visible). Shift is subtracted from the center, same sign as the live tilt.
from quick import G, live_book, make_book, center, grade  # noqa: F401
import numpy as np

CFG = {1.0: dict(k=1.5, clip=30.0), 3.0: dict(k=1.0, clip=20.0)}


def winter_book(months, a):
    """Live book with the tilt scaled by (1-a) on rows whose month is in months; the rest is unchanged."""
    def book(scale):
        cfg = CFG[scale]
        s = G.s_blend.to_numpy()
        w = G.month.isin(months).to_numpy()
        shift = -np.where(w, (1 - a) * cfg["k"] * np.clip(s, -cfg["clip"], cfg["clip"]), 0.0)
        return make_book(scale, center_shift=shift)
    return book


grade("regime6: base winter Dec-Feb tilt off (a=0)", winter_book({12, 1, 2}, 0.0))
grade("regime6: alt A winter Dec-Feb half tilt (a=0.5)", winter_book({12, 1, 2}, 0.5))
grade("regime6: alt B Nov-Feb tilt off (a=0)", winter_book({11, 12, 1, 2}, 0.0))
