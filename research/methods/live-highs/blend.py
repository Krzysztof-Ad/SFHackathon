"""Blend the hourly ridge S_hat with the day-level forecast: s = S_hat + w * (pred2 - S_hat); grade by half and recency."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from harness import evaluate, FEEDBACK
from harness2 import load2, rule_book, native_book2, deployed_s_hat

hours, residual = load2()
day = hours.index.normalize()
wf = pd.read_parquet("s_hat.parquet").s_hat.reindex(hours.index)
s1 = np.where(wf.notna(), wf, deployed_s_hat(hours))
p2 = pd.read_parquet("pred2_s_hat.parquet").s_hat.reindex(hours.index)
s2 = np.where(p2.notna(), p2, s1)
REC = pd.Timestamp("2026-05-26", tz="UTC")
for scale, span, cfgs in ((1.0, 14.0, ((1.0, 20), (1.5, 30))), (3.0, 18.0, ((0.75, 20), (1.0, 20)))):
    base = {fb: evaluate(hours, residual, native_book2(hours, scale), feedback=fb * FEEDBACK, native_scale=scale) for fb in (1, 2)}
    for k, clip in cfgs:
        for w in (0.0, 0.5, 1.0):
            s = s1 + w * (s2 - s1)
            out = []
            for fb in (1, 2):
                res = evaluate(hours, residual, rule_book(hours, s, k=k, clip=clip, buy=(4.5, span), sell=(4.5, span), scale=scale),
                               feedback=fb * FEEDBACK, native_scale=scale)
                d = (res.pnl - base[fb].pnl).groupby(day).sum()
                t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
                q = "/".join(f"{x.sum()/1e3:+.0f}" for x in np.array_split(d, 4))
                out.append(f"fb{fb} d {d.sum()/1e3:>+6,.0f}k t {t:+.2f} q {q} rec {d[d.index >= REC].sum()/1e3:+.0f} L60 {d.iloc[-60:].sum()/1e3:+.0f}")
            print(f"{int(60*scale)}MW k{k} c{clip} w{w}: " + " | ".join(out), flush=True)
