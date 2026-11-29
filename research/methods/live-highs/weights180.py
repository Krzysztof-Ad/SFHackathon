"""Rung weight and span variants of the live rule on the 180 MW proxy (all days and the latest 52)."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from harness import evaluate, FEEDBACK
from harness2 import load2, rule_book, native_book2, deployed_s_hat, L

hours, residual = load2()
day = hours.index.normalize()
wf = pd.read_parquet("s_hat.parquet").s_hat.reindex(hours.index)
s_hat = np.where(wf.notna(), wf, deployed_s_hat(hours))  # walk-forward where available, deployed coefficients after
recent = day >= pd.Timestamp("2026-05-26", tz="UTC")
for scale in (3.0, 1.0):
    base = {fb: evaluate(hours, residual, native_book2(hours, scale), feedback=fb * FEEDBACK, native_scale=scale) for fb in (1, 2)}
    print(f"--- scale {scale}: native {base[1].pnl.sum()/1e3:,.0f}k, recent {base[1].pnl[recent].sum()/1e3:+,.0f}k")
    for name, w, kw in [
        ("LIVE equal", np.ones(10), {}),
        ("front 1.5..0.6", np.linspace(1.5, 0.6, 10), {}),
        ("back 0.6..1.5", np.linspace(0.6, 1.5, 10), {}),
        ("back 0.3..1.7", np.linspace(0.3, 1.7, 10), {}),
        ("span10 equal", np.ones(10), dict(buy=(4.5, 10.0), sell=(4.5, 10.0))),
        ("span18 equal", np.ones(10), dict(buy=(4.5, 18.0), sell=(4.5, 18.0))),
        ("span22 equal", np.ones(10), dict(buy=(4.5, 22.0), sell=(4.5, 22.0))),
        ("buf6 span14", np.ones(10), dict(buy=(6.0, 14.0), sell=(6.0, 14.0))),
        ("buf3 span14", np.ones(10), dict(buy=(3.0, 14.0), sell=(3.0, 14.0))),
        ("k1 c10", np.ones(10), dict(k=1.0)),
        ("k0", np.ones(10), dict(k=0.0)),
    ]:
        out = []
        for fb in (1, 2):
            bid, bv, ask, sv = rule_book(hours, s_hat, scale=scale, **kw)
            wn = w / w.mean()
            bv = bv * wn[None, :]
            m = sv[:, 5:].sum(1) > 0          # non-midday rows carry 10 sell rungs
            sv[m] = sv[m] * wn[None, :]
            res = evaluate(hours, residual, (bid, bv, ask, sv), feedback=fb * FEEDBACK, native_scale=scale)
            d = (res.pnl - base[fb].pnl).groupby(day).sum()
            t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
            out.append(f"fb{fb}x d {d.sum()/1e3:>+7,.0f}k t {t:+.2f} h2 {d.iloc[len(d)//2:].sum()/1e3:>+6,.0f} recent52 {d[d.index >= pd.Timestamp('2026-05-26', tz='UTC')].sum()/1e3:>+5,.0f}")
        print(f"{name:16} " + " | ".join(out), flush=True)
