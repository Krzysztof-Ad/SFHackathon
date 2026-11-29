"""Idea center_8: trust yesterday's clearing error only when fair has not moved much.

Center shift = w * exp(-|fair - fair_lag_hour| / S) * x_lag_hour, clipped to +-20 EUR/MWh.
Variants: (w=0.4, S=20) base, (w=0.4, S=10), (w=0.6, S=40).
"""
from quick import G, grade, make_book
import numpy as np


def shift_fn(w, S):
    """Return a book function whose center is shifted by the decayed yesterday-error term.

    w is the persistence weight at zero fair change, S the EUR/MWh scale of the decay in |fair - fair_lag_hour|.
    Missing x_lag_hour is treated as 0; missing fair_lag_hour gives a zero weight."""
    x = np.nan_to_num(G.x_lag_hour.to_numpy(), nan=0.0)
    df = np.abs(G.fair.to_numpy() - np.nan_to_num(G.fair_lag_hour.to_numpy(), nan=1e9))
    wgt = w * np.exp(-df / S)
    shift = np.clip(wgt * x, -20, 20)

    def book(sc):
        return make_book(sc, center_shift=shift)

    return book


grade("center8: base w0.4 S20", shift_fn(0.4, 20.0))
grade("center8: w0.4 S10", shift_fn(0.4, 10.0))
grade("center8: w0.6 S40", shift_fn(0.6, 40.0))
