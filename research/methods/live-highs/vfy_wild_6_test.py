"""Verifier: center shift = clip(-b*(fair - same-UTC-day mean fair), +-10); grid of b."""
from quick import G, make_book, grade
import numpy as np
f = G.fair.to_numpy()
d = np.asarray(G.index.normalize())
_, inv = np.unique(d, return_inverse=True)
fm = np.bincount(inv, f) / np.bincount(inv)
shape = f - fm[inv]
print("shape sd", shape.std(), "frac clipped at b=.2", np.mean(np.abs(0.2*shape) > 10))
for b in [0.05, 0.15, 0.20, 0.25, 0.30]:
    sh = np.clip(-b*shape, -10, 10)
    grade(f"vfy6 b={b}", lambda scale, sh=sh: make_book(scale, center_shift=sh), save=False)
