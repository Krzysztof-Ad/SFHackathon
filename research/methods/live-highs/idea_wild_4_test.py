# Own-impact throttle: cut MW in hours where our own book moved yesterday's clearing a lot.
# imp = |x_lag_hour - x0_lag_hour| (EUR moved by our book yesterday, same hour).
# f = clip(1 - a*(imp - T)/10, 0.5, 1); scale MW by f. Limits unchanged, caps stay satisfied (f <= 1).
import numpy as np
from quick import G, live_book, grade

HOURS = G.hour.to_numpy()
IMP = np.abs(G.x_lag_hour - G.x0_lag_hour).fillna(0).to_numpy()
INNER_ROWS = (HOURS >= 10) & (HOURS <= 15)  # midday rows: sell MW sits on the outer 5 rungs


def make_book_fn(a, inner_only):
    def my_book(scale):
        bid, bv, ask, sv = live_book(scale)
        bv = np.array(bv, dtype=float, copy=True)
        sv = np.array(sv, dtype=float, copy=True)
        T = 2.0 * scale
        f = np.clip(1.0 - a * (IMP - T) / 10.0, 0.5, 1.0)  # per hour
        if not inner_only:
            bv = bv * f[:, None]
            sv = sv * f[:, None]
        else:
            # Only the 3 innermost rungs (index 0..2) are throttled.
            mb = np.ones_like(bv)
            mb[:, :3] = f[:, None]
            bv = bv * mb
            ms = np.ones_like(sv)
            ms[:, :3] = np.where(INNER_ROWS[:, None], 1.0, f[:, None])  # midday sells untouched
            sv = sv * ms
        return bid, bv, ask, sv
    return my_book


grade("wild4: base a=0.5 T=2*scale all rungs", make_book_fn(0.5, False))
grade("wild4: alt a=0.3 T=2*scale all rungs", make_book_fn(0.3, False))
grade("wild4: alt a=1.0 T=2*scale all rungs", make_book_fn(1.0, False))
