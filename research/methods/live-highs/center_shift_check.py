"""Stress the few center-shift candidates: 2x feedback and 180 MW proxy (x3 MW vs native x3)."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np
from center_shift import hours, residual, evaluate, native_book, run, stats, feat, TIGHT, NATIVE_OFFSETS, FEEDBACK
base = evaluate(hours, residual, native_book(hours)); base2 = evaluate(hours, residual, native_book(hours), feedback=2*FEEDBACK)
base3 = evaluate(hours, residual, native_book(hours, 3.0), native_scale=3.0)
z = np.zeros(len(hours))
cands = {"tight14": (z, TIGHT), "x10 .25 t14": (0.25*np.clip(feat("x",10),-20,20), TIGHT),
         "e30 .5 nat": (0.5*np.clip(feat("e",30),-20,20), NATIVE_OFFSETS), "e30 .25 t14": (0.25*np.clip(feat("e",30),-20,20), TIGHT)}
for k,(s,o) in cands.items():
    r2 = stats(run(s,o,fb=2*FEEDBACK), base2); r3 = stats(run(s,o,scale=3.0), base3)
    print(f"{k:14} fb2 d {r2['d']:+,.0f} t {r2['t']:+.2f} | 180 d {r3['d']:+,.0f} t {r3['t']:+.2f} q "+"/".join(f"{v:+,.0f}" for v in r3['q'])+f" hi {r3['hi']:+,.0f} lo {r3['lo']:+,.0f}", flush=True)
