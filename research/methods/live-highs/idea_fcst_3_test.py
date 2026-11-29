"""Idea: scale the s_blend tilt by renewable forecaster disagreement.

r = (wind_std + solar_std) / its trailing 30-day median, clipped to [0.5, 2]. The tilt
s2 = s_blend * r**a. Variants: a = -0.5 (base), +0.5, -1.0.
"""
from quick import G, grade, make_book
import numpy as np

u = G.wind_std.fillna(0) + G.solar_std.fillna(0)
base = u.rolling(720, min_periods=48).median().shift(24).bfill()
r = np.clip((u / base.replace(0, np.nan)).fillna(1.0).to_numpy(), 0.5, 2.0)


def make_fn(a):
    s2 = G.s_blend.to_numpy() * r ** a

    def book(scale):
        return make_book(scale, s=s2)

    return book


for a, label in [(-0.5, "fcst3: disagreement tilt a=-0.5 (base)"),
                 (0.5, "fcst3: disagreement tilt a=+0.5"),
                 (-1.0, "fcst3: disagreement tilt a=-1.0")]:
    grade(label, make_fn(a))
