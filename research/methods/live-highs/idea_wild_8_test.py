"""Idea wild_8: volatility-scaled ladder span from last week's |spread| and forecaster disagreement.

Scales the distance of each rung from the center (buy rungs below, sell rungs above, outside midday
sells in hours 10..15 UTC) by f = clip((v/median v)^p * (1 + q*(u/median u - 1)), 0.7, 1.6), where
v = absspread_7d (7-day mean |settlement - clearing| ending D-2) and u = wind_std + solar_std
(forecaster disagreement). MW per rung is unchanged; only the limits move.
"""
from quick import G, live_book, center, grade
import numpy as np


def make_vol_book(p, q):
    def book(scale):
        bid, bv, ask, sv = live_book(scale)
        c = center(scale)[:, None]
        v = G.absspread_7d.fillna(G.absspread_7d.median()).to_numpy()
        u = (G.wind_std + G.solar_std).fillna(0).to_numpy()
        z = (v / np.median(v)) ** p * (1 + q * (u / np.median(u + 1e-9) - 1))
        f = np.clip(z, 0.7, 1.6)[:, None]
        bid = c - 4.5 - (c - bid - 4.5) * f
        m = ((G.hour >= 10) & (G.hour <= 15)).to_numpy()
        ask = np.array(ask, float, copy=True)
        ask[~m] = c[~m] + 4.5 + (ask[~m] - c[~m] - 4.5) * f[~m]
        return bid, bv, ask, sv
    return book


grade("wild8: vol span p0.5 q0.0", make_vol_book(0.5, 0.0))
grade("wild8: vol span p1.0 q0.0", make_vol_book(1.0, 0.0))
grade("wild8: vol span p0.5 q0.2", make_vol_book(0.5, 0.2))
