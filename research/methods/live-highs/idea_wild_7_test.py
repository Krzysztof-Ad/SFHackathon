"""Wild idea 7: solar-driven midday far-sell rule instead of the fixed 10-15 UTC window.

Sell side in triggered hours: 5 rungs at center + {18.3, 22.1, 26.2, 30.5, 35.0}, MW equal split of cap*scale.
Trigger m = slev > T (base T=0.30; alternatives 0.20, 0.40), plus a union variant with hours 10..15 UTC.
Non-triggered hours keep the ordinary 10-rung live sell ladder (midday=None).
"""
from quick import G, live_book, make_book, center, grade
import numpy as np

OUTER = np.array([18.3, 22.1, 26.2, 30.5, 35.0])


def make_solar_book(T, union=False):
    def book(scale):
        bid, bv, _, _ = live_book(scale)
        _, _, ask, sv = make_book(scale, midday=None)
        c = center(scale)
        m = G.slev.fillna(0).to_numpy() > T
        if union:
            hr = G.hour.to_numpy()
            m = m | ((hr >= 10) & (hr <= 15))
        ask = ask.copy()
        sv = sv.copy()
        ask[m] = 1e6
        sv[m] = 0.0
        ask[m, :5] = c[m, None] + OUTER[None, :]
        sv[m, :5] = G.cap.to_numpy()[m, None] * scale / 5.0
        return bid, bv, ask, sv
    return book


grade("wild7: solar midday T=0.30", make_solar_book(0.30))
grade("wild7: solar midday T=0.20", make_solar_book(0.20))
grade("wild7: solar midday T=0.40", make_solar_book(0.40))
grade("wild7: solar midday T=0.30 OR hours 10-15", make_solar_book(0.30, union=True))
