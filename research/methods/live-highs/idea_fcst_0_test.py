"""Idea fcst_0: soft deadzone on the live spread forecast s_blend.

s2 = sign(s) * max(|s| - d, 0), so small forecasts (mostly noise, corr ~0.13) do not tilt the center.
k and clip keep their live values per scale (make_book applies them). Variants:
  base d=3.0, d=1.5, d=5.0, and d=3.0 rescaled so the mean |tilt| matches the live forecast.
Only G gate-visible columns are used for decisions.
"""
import numpy as np

from quick import G, grade, make_book

S = G.s_blend.to_numpy().astype(float)
S = np.where(np.isfinite(S), S, 0.0)


def deadzone(d, rescale=False):
    """Return the forecast array after a soft deadzone of width d (EUR/MWh).

    If rescale is True, multiply by mean|S| / mean|s2| so the average absolute tilt equals the live one.
    Returns a float array aligned with G rows.
    """
    s2 = np.sign(S) * np.maximum(np.abs(S) - d, 0.0)
    if rescale:
        s2 = s2 * (np.abs(S).mean() / np.abs(s2).mean())
    return s2


def book_fn(d, rescale=False):
    """Build a grade() book function that uses the deadzoned forecast at each scale."""
    s2 = deadzone(d, rescale)

    def fn(scale):
        return make_book(scale, s=s2)

    return fn


if __name__ == "__main__":
    grade("fcst0: deadzone d=3.0 (base)", book_fn(3.0))
    grade("fcst0: deadzone d=1.5", book_fn(1.5))
    grade("fcst0: deadzone d=5.0", book_fn(5.0))
    grade("fcst0: deadzone d=3.0 rescaled", book_fn(3.0, rescale=True))
