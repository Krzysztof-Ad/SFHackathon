"""Idea center 9: asymmetric guard. Lift sell rungs after above-fair hours, drop buy rungs after below-fair hours.

Uses only gate-visible lag columns of G (x_lag_hour / x_lag_day, filled with 0 where NaN).
"""
import numpy as np

from quick import G, grade, live_book


def _guard(w, col):
    """Return a book function that shifts sell limits up and buy limits down by w * yesterday's clearing-fair gap.

    w = fraction of the lagged gap applied as a shift; the shift is capped at 15 EUR/MWh on each side.
    col = name of the G column holding the lagged gap (EUR/MWh, NaN filled with 0).
    """
    x = np.nan_to_num(G[col].to_numpy(), nan=0.0)
    up = np.minimum(w * np.maximum(x, 0.0), 15.0)
    dn = np.minimum(w * np.maximum(-x, 0.0), 15.0)

    def book(scale):
        bid, bv, ask, sv = live_book(scale)
        ask = ask + up[:, None]
        bid = bid - dn[:, None]
        return bid, bv, ask, sv

    return book


grade("center9: asym guard x_lag_hour w=0.3", _guard(0.3, "x_lag_hour"))
grade("center9: asym guard x_lag_hour w=0.15", _guard(0.15, "x_lag_hour"))
grade("center9: asym guard x_lag_hour w=0.5", _guard(0.5, "x_lag_hour"))
