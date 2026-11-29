"""Idea regime_3: widen the ladder buffer when the four forecasters disagree.

u = normalised forecaster disagreement (wind, solar, load), z = standardised u clipped to [-1, 2].
buf_h = max(4.5 + b*z, 1.0) sets the distance of the first rung from the live center on both sides.
Midday sell rungs (hours 10..15 UTC) are left as the live rule builds them. MW is unchanged.
"""
import numpy as np

from quick import G, LIVE, center, grade, live_book

SHAPE = np.linspace(0, 1, 10) ** 1.35

u = (G.wind_std / G.wind_installed_mw + G.solar_std / G.solar_installed_mw + G.load_std / G.L)
u = u.replace([np.inf, -np.inf], np.nan).fillna(0).to_numpy()
z = np.clip((u - np.nanmedian(u)) / np.nanstd(u), -1.0, 2.0)
hr = G.hour.to_numpy()
mid = (hr >= 10) & (hr <= 15)


def make_book(b, span_z=0.0):
    """Return a book_fn that widens (or narrows) the buffer by b*z, optionally scaling the span by (1 + span_z*z)."""
    def book(scale):
        bid, bv, ask, sv = live_book(scale)
        c = center(scale)
        cfg = LIVE[scale]
        buf = np.maximum(4.5 + b * z, 1.0)
        span = cfg["span"] * (1.0 + span_z * z)
        off = buf[:, None] + span[:, None] * SHAPE[None, :]
        bid = c[:, None] - off
        ask = ask.copy()
        ask[~mid] = (c[:, None] + off)[~mid]
        return bid, bv, ask, sv
    return book


grade("regime3: base b=2.0", make_book(2.0))
grade("regime3: A b=1.0", make_book(1.0))
grade("regime3: B b=4.0 span*(1+0.15z)", make_book(4.0, span_z=0.15))
