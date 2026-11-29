"""Idea geom_0: extend the outer-sell block (5 far sell rungs, equal MW) to evening ramp hours.

Base: hours 17..20 UTC. Alt A: morning ramp 6..8 UTC. Alt B: hours 16..21 UTC with offsets shifted -4.
Each variant moves all sell MW of the affected hours onto 5 far rungs; side totals are preserved.
"""
import numpy as np

from quick import G, center, grade, live_book  # noqa: F401

OFF_BASE = np.array([18.3, 22.1, 26.2, 30.5, 35.0])


def make_variant(hours, off):
    """Return a book function that moves sell MW of the given UTC hours onto 5 far rungs at center + off."""
    hours = list(hours)

    def book(scale):
        bid, bv, ask, sv = live_book(scale)
        c = center(scale)
        m = np.isin(G.hour.to_numpy(), hours)
        tot = sv[m].sum(1)
        ask[m] = 1e6
        sv[m] = 0.0
        ask[np.ix_(m, range(5))] = c[m, None] + off[None, :]
        sv[np.ix_(m, range(5))] = (tot / 5)[:, None]
        return bid, bv, ask, sv

    return book


grade("geom0:base evening 17-20", make_variant([17, 18, 19, 20], OFF_BASE))
grade("geom0:altA morning 6-8", make_variant([6, 7, 8], OFF_BASE))
grade("geom0:altB evening 16-21 off-4", make_variant([16, 17, 18, 19, 20, 21], OFF_BASE - 4.0))
