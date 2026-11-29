"""Neighbourhood check of the mid-hour outer-sell rule on tight14 (hour window), 60 and 180 MW."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np
from harness import load, evaluate, native_book, summarize, FEEDBACK
import condev_eval as ce  # reuses loaded data and book_with (runs its main sweep on import is avoided below)
h, hours, residual = ce.h, ce.hours, ce.residual
for scale in (1.0, 3.0):
    base = evaluate(hours, residual, native_book(hours, scale), native_scale=scale)
    for lo, hi in [(9, 15), (10, 15), (10, 16), (11, 14), (8, 17), (10, 13), (12, 15)]:
        f = ((h.hod >= lo) & (h.hod <= hi)).to_numpy()
        ce.report(f"t14 move {lo}-{hi} x{scale:g}", ce.book_with(f, ce.TIGHT, "move", scale), base, scale)
