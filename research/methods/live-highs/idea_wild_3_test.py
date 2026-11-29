"""Directional span stretch: widen the sell ladder after rival up-pressure yesterday, the buy ladder after down-pressure."""
import numpy as np
from quick import G, live_book, center, grade


def make_wild3(a, clip_fs=False):
    def my_book(scale):
        bid, bv, ask, sv = live_book(scale)
        bid, ask = np.array(bid, dtype=float), np.array(ask, dtype=float)
        c = center(scale)[:, None]
        p = G.x0_lag_day.fillna(0).to_numpy()
        fs = (1 + a * np.maximum(0, p) / 15.0)[:, None]
        fb = (1 + a * np.maximum(0, -p) / 15.0)[:, None]
        if clip_fs:
            fs, fb = np.minimum(fs, 2.0), np.minimum(fb, 2.0)
        bid = c - 4.5 - (c - bid - 4.5) * fb
        m = ((G.hour >= 10) & (G.hour <= 15)).to_numpy()
        ask[~m] = c[~m] + 4.5 + (ask[~m] - c[~m] - 4.5) * fs[~m]
        ask[m] = c[m] + (ask[m] - c[m]) * fs[m]
        return bid, bv, ask, sv
    return my_book


grade("wild3: a=0.5 base", make_wild3(0.5))
grade("wild3: a=0.3", make_wild3(0.3, clip_fs=True))
grade("wild3: a=1.0 clipped", make_wild3(1.0, clip_fs=True))
