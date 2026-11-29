"""Price-proportional rung offsets: scale ladder offsets from the live center by |fair| / median(|fair|).

Base: r = clip(|fair|/median, 0.6, 1.6). Alt A: r = clip((|fair|/median)**0.5, 0.7, 1.4).
Alt B: only the span part of each offset scales (the 4.5 EUR buffer stays fixed).
"""
import numpy as np
import quick
from quick import live_book, center, grade

# The on-disk quick_cache.pkl G is stale (ends 2026-07-15, hours run to 2026-08-24).
# Rebuild the gate frame in memory only; the cache file is not written.
quick.G = quick._gate_frame()
quick._BASE = {}
G = quick.G

BUF = 4.5


def _ratio(kind):
    f = np.abs(G.fair.to_numpy(float))
    med = np.nanmedian(f)
    q = np.nan_to_num(f / med, nan=1.0)
    if kind == "base":
        return np.clip(q, 0.6, 1.6)[:, None]
    return np.clip(q ** 0.5, 0.7, 1.4)[:, None]


def _book(kind, scale):
    bid, bv, ask, sv = live_book(scale)
    bid, bv, ask, sv = (np.array(a, float) for a in (bid, bv, ask, sv))
    c = center(scale)[:, None]
    if kind == "altB":
        r = _ratio("base")
        bid = c - (BUF + (c - bid - BUF) * r)
        m = ask < 1e5
        ask = np.where(m, c + (BUF + (ask - c - BUF) * r), ask)
    else:
        r = _ratio(kind)
        bid = c - (c - bid) * r
        m = ask < 1e5
        ask = np.where(m, c + (ask - c) * r, ask)
    return bid, bv, ask, sv


def base(scale):
    return _book("base", scale)


def alt_a(scale):
    return _book("altA", scale)


def alt_b(scale):
    return _book("altB", scale)


grade("geom4: price-proportional base", base)
grade("geom4: exponent 0.5 altA", alt_a)
grade("geom4: span-only scaling altB", alt_b)
