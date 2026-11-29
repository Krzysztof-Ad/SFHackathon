# Feedback-optimal cap on the forecast-aligned side (idea_regime_2).
# Aligned side MW is scaled by fb = clip(c*|s|/0.037 / capMW, floor, 1); counter side untouched.
import numpy as np
from quick import G, live_book, grade


def make_fn(c, floor):
    def book(scale):
        bid, bv, ask, sv = live_book(scale)
        s = np.nan_to_num(G.s_blend.to_numpy().astype(float), nan=0.0)
        cap_mw = 60.0 * scale
        n = np.clip(c * np.abs(s) / 0.037, floor * cap_mw, cap_mw)
        fb = np.where(s > 0, n / cap_mw, 1.0)
        fs = np.where(s < 0, n / cap_mw, 1.0)
        bv = bv * fb[:, None]
        sv = sv * fs[:, None]
        return bid, bv, ask, sv
    return book


grade("regime2: base c=1.0 floor=0.33", make_fn(1.0, 0.33))
grade("regime2: alt A c=0.5 floor=0.25", make_fn(0.5, 0.25))
grade("regime2: alt B c=2.0 floor=0.5", make_fn(2.0, 0.5))
