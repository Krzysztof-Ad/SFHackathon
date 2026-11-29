"""Scarcity asymmetry idea: on high-utilisation hours push sells out and pull buys in; on surplus hours
(low residual load) do the mirror image. Base plus two alternatives, one grade() call each."""
import numpy as np

from quick import G, grade, live_book

U = G.util.to_numpy(float)
R = G.R.to_numpy(float)
HOUR = G.hour.to_numpy()
MID = (HOUR >= 10) & (HOUR <= 15)


def variant(qh, ql, d, f):
    """Return a book function for one parameter set. hi = top (1 - qh) utilisation hours,
    lo = bottom ql residual-load hours; both from gate-visible G columns only."""
    hi = (U > np.nanquantile(U, qh)) & ~np.isnan(U)
    lo = (R < np.nanquantile(R, ql)) & ~np.isnan(R)

    def book(scale):
        bid, bv, ask, sv = (np.array(a, float) for a in live_book(scale))
        # Scarcity hours: sells further from center and smaller; buys pulled toward center.
        ask[hi & ~MID] += d
        sv[hi] *= f
        bid[hi] += d / 2
        # Surplus hours: the mirror image.
        bid[lo] -= d
        bv[lo] *= f
        ask[lo & ~MID] -= d / 2
        return bid, bv, ask, sv

    return book


VARIANTS = [
    ("regime4: base qh0.9 ql0.1 d4 f0.7", 0.9, 0.1, 4.0, 0.7),
    ("regime4: altA qh0.8 ql0.2 d3 f1.0", 0.8, 0.2, 3.0, 1.0),
    ("regime4: altB qh0.95 ql0.05 d8 f0.5", 0.95, 0.05, 8.0, 0.5),
]

if __name__ == "__main__":
    for label, qh, ql, d, f in VARIANTS:
        grade(label, variant(qh, ql, d, f))
