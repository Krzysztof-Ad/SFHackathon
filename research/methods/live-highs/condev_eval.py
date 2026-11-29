"""Conditional EV of fills: test inner-sell drop/move rules on native and tight14 ladders in the exact harness."""
import numpy as np, pandas as pd
from harness import load, evaluate, native_book, ladder_book, summarize, FEEDBACK, NATIVE_OFFSETS
from condev_feats import features
L = np.linspace(0, 1, 10) ** 1.35
TIGHT = 4.5 + 14 * L
hours, residual, market = load()
h = features(hours, market)
day = h.day; days = np.array(sorted(day.unique()))
mid = (h.hod >= 10) & (h.hod <= 15)

# walk-forward flag: per cell (hod group x util tercile with expanding past cutoffs), mean spread of hours with
# x in (4.5,18) using days <= D-2 only; flag if mean > thr and count >= 30.
hg = pd.cut(h.hod, [-1, 5, 9, 15, 19, 23], labels=False).to_numpy()
def wf_flag(thr=0.0, mincount=30, col="util"):
    flag = np.zeros(len(h), bool)
    v = h[col].to_numpy(); x = h.x.to_numpy(); sp = h.spread.to_numpy(); dv = day.to_numpy()
    for d in days:
        past = dv <= d - np.timedelta64(2, "D"); cur = dv == d
        if past.sum() < 24 * 20: continue
        q1, q2 = np.nanquantile(v[past], [1/3, 2/3])
        tp = np.digitize(v, [q1, q2])
        sel = past & (x > 4.5) & (x < 18)
        for c in range(5):
            for t in range(3):
                m = sel & (hg == c) & (tp == t)
                if m.sum() >= mincount and sp[m].mean() > thr:
                    flag[cur & (hg == c) & (tp == t)] = True
    return flag

def book_with(flag, base_off, flagged_mode, scale=1.0):
    mw = 6.0 * scale
    so = np.tile(base_off, (len(h), 1)); smw = np.full((len(h), 10), mw)
    if flagged_mode == "drop":
        smw[flag] = np.where(base_off < 18, 0.0, mw)
    elif flagged_mode == "move":  # put the side's full MW on rungs >= 18 (native outer offsets)
        outer = NATIVE_OFFSETS[NATIVE_OFFSETS >= 18]
        o = np.concatenate([outer, np.full(10 - len(outer), 99.0)]); w = np.where(o < 99, 60 * scale / len(outer), 0.0)
        so[flag] = o; smw[flag] = w
    elif flagged_mode == "native":
        so[flag] = NATIVE_OFFSETS
    if base_off is NATIVE_OFFSETS and flagged_mode == "none":
        return native_book(hours, scale)
    return ladder_book(h.fair.to_numpy(), base_off, mw, so, smw)

def report(label, book, base, scale, fb=FEEDBACK):
    res = evaluate(hours, residual, book, feedback=fb, native_scale=scale)
    daily = summarize(hours, res, base, label)
    sp = h.spread.groupby(day).mean(); d = daily - base.pnl.groupby(day).sum()
    print(f"    hi>30 d {d[sp > 30].sum():+,.0f}  lo<-30 d {d[sp < -30].sum():+,.0f}  gross d {res.gross.sum() - base.gross.sum():+,.0f}")
    return res

if __name__ == "__main__":
  flags = {"mid": mid.to_numpy(), "wf_util0": wf_flag(0.0), "wf_util3": wf_flag(3.0)}
  for k, f in flags.items(): print(k, "flagged share", f.mean().round(3))
  for scale in (1.0, 3.0):
      for fb in (FEEDBACK, 2 * FEEDBACK):
          print(f"\n######## scale {scale} feedback {fb:.4f}")
          base = evaluate(hours, residual, native_book(hours, scale), feedback=fb, native_scale=scale)
          summarize(hours, base, None, "native")
          t14 = report("tight14", book_with(np.zeros(len(h), bool), TIGHT, "none", scale), base, scale, fb)
          for k, f in flags.items():
              for mode in ("drop", "move"):
                  report(f"nat {k} {mode}", book_with(f, NATIVE_OFFSETS, mode, scale), base, scale, fb)
              for mode in ("native", "drop", "move"):
                  report(f"t14 {k} {mode}", book_with(f, TIGHT, mode, scale), base, scale, fb)
