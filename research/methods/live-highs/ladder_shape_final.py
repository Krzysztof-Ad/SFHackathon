"""Ladder-shape family: neighbourhood + 2x-feedback stress for the leading asymmetric shapes."""
import warnings; warnings.filterwarnings("ignore")
import sys
from ladder_shape_search import run
sc = int(sys.argv[1])
for cfg in [(2, 14, 0, 4.5, 17, 0), (2, 14, 0, 4.5, 24, 0), (2, 14, 0, 6, 20, 0), (2, 14, 0, 4.5, 20, -1), (3, 12, 0, 4.5, 20, 0),
            (2, 14, 0, 4.5, 20, 0), (4.5, 14, 0, 4.5, 20, 0)]:
    o = run(cfg, sc, fb2=True)
    print(f"{str(cfg):38} d {o['d']:+9.0f} t {o['t']:+.2f} q {o['q']} hi {o['hi']:+8.0f} lo {o['lo']:+8.0f} gross {o['gross']:+9.0f} fb2 {o['d_fb2']:+9.0f}", flush=True)
