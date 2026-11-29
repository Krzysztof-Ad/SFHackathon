"""Grade the live profile and nearby settings on the real rival books of recent rounds.

Usage: ./run.sh grade_live.py FIRST_DAY [cap]     (cap 60 or 180 filters days by the round's MW cap)
Run `./run.sh harness2.py build` first to add newly settled days. The forecast is the deployed one:
the installed profile's tilt (hourly + day blend) recomputed from each day's gate outlook.
"""
import json
import sys
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
from harness import FEEDBACK, STATE, evaluate  # noqa: E402
from harness2 import cand, load2, native_book2, rule_book  # noqa: E402

first = pd.Timestamp(sys.argv[1], tz="UTC")
cap = float(sys.argv[2]) if len(sys.argv) > 2 else None
hours, residual = load2()
keep = np.flatnonzero((hours.index >= first) & ((hours.cap.round() == cap) if cap else True))
hours, residual = hours.iloc[keep], [residual[i] for i in keep]
day = hours.index.normalize()
profile = json.loads((STATE / "live/ladder.json").read_text())
entry = profile[str(int(cap))] if cap else profile["60"]
tilt = dict(entry["tilt"], k=1.0, clip=1e9)
s = np.concatenate([cand.spread_tilt(hours[day == d], tilt) for d in day.unique()])
shape = (hours.fair - hours.fair.groupby(day).transform("mean")).to_numpy()
K, C, SP, B = entry["tilt"]["k"], entry["tilt"]["clip"], entry["buy_offsets"][-1] - 4.5, entry.get("shape_b", 0.0)
base = evaluate(hours, residual, native_book2(hours))
print(f"{day.nunique()} days from {first.date()} cap {cap or 'any'}: actual {hours.pnl.sum()/1e3:+,.0f}k, native replay {base.pnl.sum()/1e3:+,.0f}k, "
      f"mean spread {hours.spread.mean():+.1f}, mean |x| {(hours.da - hours.fair).abs().mean():.1f}, mean x {(hours.da - hours.fair).mean():+.1f}, "
      f"mean |net|/cap actual {(hours.net.abs() / hours.cap).mean():.2f}")


def run(label, k=K, clip=C, span=SP, b=B, midday=(10, 15), **kw):
    book = rule_book(hours, s, k=k, clip=clip, buy=(4.5, span), sell=(4.5, span), midday=midday,
                     extra_shift=np.clip(-b * shape, -10, 10), **kw)
    res = evaluate(hours, residual, book)
    d = (res.pnl - base.pnl).groupby(day).sum()
    t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d))) if len(d) > 2 and d.std() > 0 else 0.0
    print(f"{label:26} tot {res.pnl.sum()/1e3:>+8,.0f}k  vs native {d.sum()/1e3:>+7,.0f}k t {t:+.2f} halves "
          + "/".join(f"{h.sum()/1e3:+.0f}" for h in np.array_split(d, 2)) + f"  |net|/cap {(res.net.abs() / hours.cap).mean():.2f}", flush=True)


run(f"LIVE k{K} c{C} sp{SP:g} b{B}")
for k, c in ((0.0, 10), (0.5, 10), (1.0, 20), (1.5, 30), (2.0, 40), (3.0, 60)):
    run(f"k{k} c{c}", k=k, clip=c)
for sp in (8.0, 14.0, 18.0, 24.0, 30.5, 45.0):
    run(f"span {sp:g}", span=sp)
run("no midday rule", midday=None)
run("no shape shrink", b=0.0)
run("shape b 0.15", b=0.15)
