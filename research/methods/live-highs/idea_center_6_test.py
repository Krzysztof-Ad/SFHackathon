"""Idea center_6: widen only the side that was filled heavily yesterday (point-in-time net_lag_day).

Base T=0.5, E=3 EUR/MWh; variants (T=0.5, E=6) and (T=0.3, E=3). MW unchanged, so caps hold.
"""
from quick import G, live_book, grade
import numpy as np


def make_widen(T, E):
    def my_book(scale):
        bid, bv, ask, sv = live_book(scale)
        bid = np.array(bid, dtype=float, copy=True)
        ask = np.array(ask, dtype=float, copy=True)
        bv = np.array(bv, dtype=float, copy=True)
        sv = np.array(sv, dtype=float, copy=True)
        n = np.nan_to_num(G.net_lag_day.to_numpy(), nan=0.0)
        e_b = np.where(n > T, E, 0.0)
        e_s = np.where(n < -T, E, 0.0)
        bid = bid - e_b[:, None]
        ask = ask + e_s[:, None]
        return bid, bv, ask, sv
    return my_book


grade("center6: T=0.5 E=3 (base)", make_widen(0.5, 3.0))
grade("center6: T=0.5 E=6", make_widen(0.5, 6.0))
grade("center6: T=0.3 E=3", make_widen(0.3, 3.0))
