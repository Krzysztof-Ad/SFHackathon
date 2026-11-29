# Idea wild_2: rival-pressure magnitude sets per-hour ladder span (not center).
# Hours where yesterday's team-free clearing was far from fair get wider rung spacing.
from quick import G, live_book, center, grade
import numpy as np


def make_fn(b):
    def book(scale):
        bid, bv, ask, sv = live_book(scale)
        bid = np.array(bid, float)
        ask = np.array(ask, float)
        c = center(scale)[:, None]
        p = np.abs(G.x0_lag_hour.fillna(G.x0_lag_day).fillna(0).to_numpy())
        f = np.clip(1 + b * (p - np.median(p)) / 15.0, 0.7, 1.6)[:, None]
        bid = c - 4.5 - (c - bid - 4.5) * f
        m = ((G.hour >= 10) & (G.hour <= 15)).to_numpy()
        ask[~m] = c[~m] + 4.5 + (ask[~m] - c[~m] - 4.5) * f[~m]
        return bid, bv, ask, sv
    return book


grade("wild2: b=0.5", make_fn(0.5))
grade("wild2: b=0.25", make_fn(0.25))
grade("wild2: b=1.0", make_fn(1.0))
