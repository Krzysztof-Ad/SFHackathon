"""Hour-pair shape shrink: shift each hour's center by -b * (fair - day mean fair), clipped to +-10 EUR.

b = 0.10 (base), 0.20 and -0.10 (opposite sign). Uses only G columns (gate-visible).
"""
from quick import G, live_book, make_book, grade  # noqa: E402
import numpy as np  # noqa: E402

day = G.index.normalize()
fm = G.fair.groupby(day).transform("mean").to_numpy()
shape = G.fair.to_numpy() - fm


def shape_book(b):
    """Return a book_fn that shifts centers by -b * shape, clipped to +-10 EUR/MWh."""
    shift = np.clip(-b * shape, -10.0, 10.0)

    def book(scale):
        return make_book(scale, center_shift=shift)

    return book


for b, label in [(0.10, "wild6: shape shrink b=0.10"),
                 (0.20, "wild6: shape shrink b=0.20"),
                 (-0.10, "wild6: shape shrink b=-0.10")]:
    grade(label, shape_book(b))
