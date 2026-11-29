"""Agreement gate between s_hourly and s_blend: shrink the tilt when the two forecasts disagree in sign."""
from quick import G, make_book, grade
import numpy as np

sh = G.s_hourly.to_numpy()
sb = G.s_blend.to_numpy()
agree = np.sign(sh) == np.sign(sb)


def gated_book(f):
    # Keep s_blend where the forecasts agree in sign; scale it by f where they disagree.
    s2 = np.where(agree, sb, f * sb)
    def book(scale):
        return make_book(scale, s=s2)
    return book


def mag_book(scale):
    # Keep the common sign with the smaller magnitude; zero the tilt on disagreement.
    s2 = np.where(agree, np.sign(sb) * np.minimum(np.abs(sh), np.abs(sb)), 0.0)
    return make_book(scale, s=s2)


grade("fcst4: agree gate f=0.5", gated_book(0.5))
grade("fcst4: agree gate f=0.0", gated_book(0.0))
grade("fcst4: agree magnitude min", mag_book)
