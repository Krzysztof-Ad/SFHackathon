"""k2: pred2 tilt settings grid (k x clip x span x midday) plus conditional-midday, asymmetric and counter-side-cut variants."""
import warnings; warnings.filterwarnings("ignore")
import sys, itertools, multiprocessing as mp
import numpy as np, pandas as pd
from harness import evaluate, FEEDBACK, NATIVE_OFFSETS
from harness2 import load2, native_book2, deployed_s_hat, L

hours, residual = load2()
day = hours.index.normalize()
wf = pd.read_parquet("s_hat.parquet").s_hat.reindex(hours.index)
s1 = np.where(wf.notna(), wf, deployed_s_hat(hours))
p2 = pd.read_parquet("pred2_s_hat.parquet").s_hat.reindex(hours.index)
s2 = np.where(p2.notna(), p2, s1)
REC = pd.Timestamp("2026-05-26", tz="UTC")
HR = hours.index.hour.to_numpy()
FAIR = hours.fair.to_numpy()
OUTER = NATIVE_OFFSETS[NATIVE_OFFSETS >= 18.0]


def book(k, clip, span, mid, asym, cut, scale, s=s2):
    """Ladder book: mid in {None,'all','pos'}; asym shifts only the forecast-aligned side; cut halves counter side MW when |s|>10."""
    n = len(hours)
    mw = (hours.cap.to_numpy() / 10.0 * scale)[:, None]
    sh = k * np.clip(s, -clip, clip)
    cb = FAIR + (np.where(sh > 0, sh, 0) if asym else sh)
    ca = FAIR + (np.where(sh < 0, sh, 0) if asym else sh)
    off = 4.5 + span * L
    bid = cb[:, None] - off[None, :]; ask = ca[:, None] + off[None, :]
    bv = np.broadcast_to(mw, (n, 10)).copy(); sv = bv.copy()
    if cut:
        bv[s < -10] *= 0.5; sv[s > 10] *= 0.5
    if mid:
        m = (HR >= 10) & (HR <= 15)
        if mid == "pos":
            m &= s > 0
        tot = sv[m].sum(1)
        ask[m] = 1e6; sv[m] = 0.0
        ask[np.ix_(m, range(len(OUTER)))] = ca[m, None] + OUTER[None, :]
        sv[np.ix_(m, range(len(OUTER)))] = tot[:, None] / len(OUTER)
    return bid, bv, ask, sv


BASE = {}
def base(scale, fb):
    key = (scale, fb)
    if key not in BASE:
        BASE[key] = evaluate(hours, residual, native_book2(hours, scale), feedback=fb * FEEDBACK, native_scale=scale).pnl
    return BASE[key]


def run(cfg):
    out = [cfg]
    for scale in (1.0, 3.0):
        b = book(*cfg, scale)
        r = {}
        for fb in (1, 2):
            res = evaluate(hours, residual, b, feedback=fb * FEEDBACK, native_scale=scale)
            d = (res.pnl - base(scale, fb)).groupby(day).sum()
            if fb == 1:
                t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
                r.update(d=d.sum(), t=t, q=[x.sum() for x in np.array_split(d, 4)], rec=d[d.index >= REC].sum(),
                         worst=res.pnl.groupby(day).sum().min(), worstd=d.min())
            else:
                r["fb2"] = d.sum()
        out.append(r)
    return out


def fmt(o):
    cfg, a, b = o
    k, c, sp, mid, asym, cut = cfg
    lab = f"k{k} c{c} sp{sp} mid={mid} asym={int(asym)} cut={int(cut)}"
    f = lambda r: (f"d {r['d']/1e3:+6.0f}k t {r['t']:+.2f} q " + "/".join(f"{x/1e3:+.0f}" for x in r['q']) +
                   f" rec {r['rec']/1e3:+.0f} worst {r['worst']/1e3:+.0f} wd {r['worstd']/1e3:+.0f} fb2 {r['fb2']/1e3:+.0f}")
    return f"{lab:42} | 60: {f(a)} | 180: {f(b)}"


if __name__ == "__main__":
    for sc in (1.0, 3.0):
        for fb in (1, 2):
            base(sc, fb)
    grid = [(k, c, sp, mid, False, False) for k in (0.5, 0.75, 1, 1.5, 2) for c in (10, 15, 20, 30)
            for sp in (10, 14, 18) for mid in ("all", None)]
    extra = []
    for k, c in ((0.5, 10), (1, 20), (1, 30), (1.5, 20), (2, 30)):
        for sp in (14, 18):
            extra += [(k, c, sp, "pos", False, False), (k, c, sp, "all", True, False), (k, c, sp, "all", False, True),
                      (k, c, sp, "pos", True, True)]
    with mp.get_context("fork").Pool(8) as pool:
        for o in pool.imap_unordered(run, extra + grid):
            print(fmt(o), flush=True)
