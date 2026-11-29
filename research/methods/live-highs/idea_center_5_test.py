"""Idea center_5: lean the ladder center against yesterday's mean net position (day mean net/cap).

shift = -c * sign(n) * max(|n| - 0.3, 0) / 0.7, n = yesterday's mean net/cap (NaN -> 0).
Base c=4 EUR/MWh; alternatives c=2 and c=8; sign-flipped c=-4 checks persistence.
"""
import numpy as np
from quick import G, live_book, make_book, grade


def make_shift_book(c):
    def book(scale):
        n = np.nan_to_num(G.net_lag_day.to_numpy(), nan=0.0)
        shift = -c * np.sign(n) * np.maximum(np.abs(n) - 0.3, 0.0) / 0.7
        return make_book(scale, center_shift=shift)
    return book


if __name__ == "__main__":
    for c, label in [(4.0, "center5: base c=4"), (2.0, "center5: alt c=2"),
                     (8.0, "center5: alt c=8"), (-4.0, "center5: sign-flip c=-4")]:
        grade(label, make_shift_book(c))
