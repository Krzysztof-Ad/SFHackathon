"""Dead-zone center shift: correct the live center only when yesterday's mean day error is extreme.

shift = w * sign(x) * max(|x| - T, 0), clipped to +-15 EUR/MWh, where x = G.x_lag_day (D-1 mean of clearing - fair).
Uses gate-visible G columns only.
"""
from quick import G, grade, make_book
import numpy as np

_XD = np.nan_to_num(G.x_lag_day.to_numpy(dtype=float), nan=0.0)


def dead_zone_shift(T, w):
    """Per-hour EUR/MWh center shift from yesterday's mean day error x_lag_day (NaN -> 0).

    Errors inside the +-T dead zone give zero shift; beyond it the excess is scaled by w and clipped to +-15.
    Returns an array aligned with G rows."""
    return np.clip(w * np.sign(_XD) * np.maximum(np.abs(_XD) - T, 0.0), -15.0, 15.0)


def make_variant(T, w):
    """Book function for grade(): the live rule with the dead-zone shift applied to the center."""
    shift = dead_zone_shift(T, w)

    def book(sc):
        return make_book(sc, center_shift=shift)

    return book


grade("center2: T15 w0.5 (base)", make_variant(15.0, 0.5))
grade("center2: T8 w0.4", make_variant(8.0, 0.4))
grade("center2: T25 w0.7", make_variant(25.0, 0.7))
