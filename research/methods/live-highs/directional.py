"""How much of the spread forecast do we use? Pure and partial directional books versus the live rule."""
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
sp = hours.spread.to_numpy()
for name, s in (("S_hat", s1), ("pred2", s2)):
    e = np.sign(s) * sp
    q = [x.mean() for x in np.array_split(e, 4)]
    print(f"{name}: corr {np.corrcoef(s, sp)[0,1]:.3f} hit {np.mean(e > 0):.3f} E[sign*spread] {e.mean():.2f} EUR/MWh quarters {np.round(q, 2)} recent {e[day >= REC].mean():.2f} "
          f"| by |s|>5: {e[np.abs(s) > 5].mean():.2f} (n={np.mean(np.abs(s) > 5):.2f}) >10: {e[np.abs(s) > 10].mean():.2f} (n={np.mean(np.abs(s) > 10):.2f})")


def directional(s, scale, frac=1.0, tau=0.0, s0=None):
    """Marketable order of frac*cap on the forecast side (size ramps to full at |s| = s0 if given)."""
    cap = hours.cap.to_numpy() * scale
    size = frac * cap * (np.clip(np.abs(s) / s0, 0, 1) if s0 else 1.0) * (np.abs(s) > tau)
    f = hours.fair.to_numpy()
    bid = np.where(s > 0, 900.0, -400.0)[:, None]; ask = np.where(s < 0, -400.0, 1100.0)[:, None]
    return bid, np.where(s > 0, size, 0.0)[:, None], ask, np.where(s < 0, size, 0.0)[:, None]


def combine(a, b):
    """Stack two books' rungs (caller keeps per-side MW within the cap)."""
    return tuple(np.concatenate([x, y], axis=1) for x, y in zip(a, b))


def report(label, mk):
    out = []
    for scale in (1.0, 3.0):
        for fb in (1, 2):
            base = evaluate(hours, residual, native_book2(hours, scale), feedback=fb * FEEDBACK, native_scale=scale)
            res = evaluate(hours, residual, mk(scale), feedback=fb * FEEDBACK, native_scale=scale)
            d = (res.pnl - base.pnl).groupby(day).sum()
            if fb == 1:
                t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
                q = "/".join(f"{x.sum()/1e3:+.0f}" for x in np.array_split(d, 4))
                out.append(f"{int(60*scale)}MW tot {res.pnl.sum()/1e3:>6,.0f}k d {d.sum()/1e3:>+6,.0f}k t {t:+.2f} q {q} rec {d[d.index >= REC].sum()/1e3:+.0f} worst {res.pnl.groupby(day).sum().min()/1e3:+.0f}")
            else:
                out.append(f"fb2 {d.sum()/1e3:+,.0f}")
    print(f"{label:26} " + " | ".join(out), flush=True)


if __name__ == "__main__":
    report("LIVE k.5 c10", lambda sc: rule_book(hours, s1, scale=sc))
    for k, c in ((1, 20), (2, 40), (3, 60), (5, 100)):
        report(f"tilt k{k} clip{c}", lambda sc: rule_book(hours, s1, k=k, clip=c, scale=sc))
    report("pure directional S_hat", lambda sc: directional(s1, sc))
    report("pure dir |s|>5", lambda sc: directional(s1, sc, tau=5))
    report("dir ramp s0=10", lambda sc: directional(s1, sc, s0=10))
    report("pure directional pred2", lambda sc: directional(s2, sc))
    report("pred2 tilt k.5 c10", lambda sc: rule_book(hours, s2, scale=sc))
    report("pred2 tilt k2 c40", lambda sc: rule_book(hours, s2, k=2, clip=40, scale=sc))
    report("pred2 tilt k3 c60", lambda sc: rule_book(hours, s2, k=3, clip=60, scale=sc))
