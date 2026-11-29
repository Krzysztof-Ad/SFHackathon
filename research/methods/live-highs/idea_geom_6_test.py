"""idea_geom_6: widen the live ladder when the wind/solar forecasters disagree.

Scale the distance of each rung from the center by r = clip(z, 0.7, 1.6), where z is the
forecaster-disagreement ratio u / median(u). Three variants:
  base: u from wind_std + solar_std over installed MW, r applied to the full rung offset.
  alt_a: u from load_std / L, r applied to the full rung offset.
  alt_b: u from wind/solar as in base, r applied only to the span part (4.5 EUR buffer kept fixed).
"""
from quick import G, center, grade, live_book
import numpy as np


def _ratio(u):
    """Clipped disagreement multiplier per hour, shape (hours, 1). Median-normalised, NaN -> 1."""
    z = (u / np.nanmedian(u)).to_numpy()
    r = np.clip(z, 0.7, 1.6)
    return np.nan_to_num(r, nan=1.0)[:, None]


def _u_base():
    """Wind plus solar forecaster std over installed MW (all gate-visible)."""
    return (G.wind_std.fillna(0) + G.solar_std.fillna(0)) / (G.wind_installed_mw + G.solar_installed_mw)


def _u_load():
    """Load forecaster std over load mix L (all gate-visible)."""
    return G.load_std.fillna(0) / G.L


def _book_full(scale, u):
    """Scale each rung's full distance from the center by r(u)."""
    r = _ratio(u)
    bid, bv, ask, sv = live_book(scale)
    c = center(scale)[:, None]
    bid = c - (c - bid) * r
    ask = np.where(ask < 1e5, c + (ask - c) * r, ask)
    return bid, bv, ask, sv


def _book_span(scale, u):
    """Scale only the span part of each rung's offset (the 4.5 EUR buffer stays fixed)."""
    r = _ratio(u)
    bid, bv, ask, sv = live_book(scale)
    c = center(scale)[:, None]
    bid = c - (4.5 + (c - bid - 4.5) * r)
    ask = np.where(ask < 1e5, c + 4.5 + (ask - c - 4.5) * r, ask)
    return bid, bv, ask, sv


def base_book(scale):
    return _book_full(scale, _u_base())


def alt_a_book(scale):
    return _book_full(scale, _u_load())


def alt_b_book(scale):
    return _book_span(scale, _u_base())


grade("geom6: base wind+solar std, full", base_book)
grade("geom6: alt A load std, full", alt_a_book)
grade("geom6: alt B wind+solar std, span only", alt_b_book)
