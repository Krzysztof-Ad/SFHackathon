"""Independent re-implementation and stress test of the tilt + midday + tight14 rule (review only)."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from harness import load, evaluate, native_book, FEEDBACK

hours, residual, market = load()
L = np.linspace(0, 1, 10) ** 1.35
OUTER = np.array([18.31, 22.13, 26.34, 30.56, 35.0])
raw = pd.read_parquet("s_hat.parquet").s_hat.reindex(hours.index).fillna(0.0)
day = hours.index.normalize()
hr = hours.index.hour.to_numpy()
dmean = raw.groupby(day).transform("mean")
rng = np.random.default_rng(0)
days = np.array(sorted(set(day)))
perm = dict(zip(days, rng.permutation(days)))
shuf = pd.Series([raw.get(perm[d] + pd.Timedelta(hours=h), 0.0) for d, h in zip(day, hr)], index=hours.index)
SH = {"raw": raw.to_numpy(), "demean": (raw - dmean).to_numpy(), "daymean": dmean.to_numpy(), "shuffle": shuf.to_numpy()}


def mk(scale, k=0.0, clip=np.inf, mid=True, span=14.0, s="raw"):
    mw = 6.0 * scale
    c = hours.fair.to_numpy() + k * np.clip(SH[s], -clip, clip)
    bid = c[:, None] - (4.5 + span * L)
    ask = c[:, None] + (4.5 + span * L)
    bv = np.full(bid.shape, mw); sv = bv.copy()
    if mid:
        m = (hr >= 10) & (hr <= 15)
        ask[m] = 1e6; sv[m] = 0
        ask[m, :5] = c[m, None] + OUTER; sv[m, :5] = 2 * mw
    return bid, bv, ask, sv


cache = {}
def run(key, scale, fb, **kw):
    kk = (key, scale, fb)
    if kk not in cache:
        book = native_book(hours, scale) if key == "native" else mk(scale, **kw)
        cache[kk] = evaluate(hours, residual, book, feedback=fb * FEEDBACK, native_scale=scale).pnl.groupby(day).sum()
    return cache[kk]


def stats(d):
    n = len(d); h = n // 2
    t = d.mean() / (d.std(ddof=1) / np.sqrt(n))
    q = "/".join(f"{x.sum()/1e3:+.0f}" for x in np.array_split(d, 4))
    return f"{d.sum()/1e3:+7.0f}k t{t:+.2f} q {q} H1 {d.iloc[:h].sum()/1e3:+.0f} H2 {d.iloc[h:].sum()/1e3:+.0f} L60 {d.iloc[-60:].sum()/1e3:+.0f} L30 {d.iloc[-30:].sum()/1e3:+.0f}"


def cmp(label, a, b, scales=(1.0, 3.0), fbs=(1, 2)):
    for sc in scales:
        for fb in fbs:
            d = run(a[0], sc, fb, **a[1]) - run(b[0], sc, fb, **b[1])
            print(f"{label:30} {int(60*sc)}MW fb{fb} {stats(d)}", flush=True)


NAT = ("native", {})
T14 = ("t14", dict(mid=False))
T14M = ("t14m", dict(mid=True))
CAND = ("cand", dict(k=0.5, clip=10))
print("== (a) candidate vs native")
cmp("cand vs native", CAND, NAT)
print("== (b) increments")
cmp("tight14 vs native", T14, NAT)
cmp("midday vs tight14", T14M, T14)
cmp("tilt vs t14+mid", CAND, T14M)
print("== (c) tilt robustness vs t14+mid (fb1)")
for k in (0.25, 0.5, 0.75, 1.0):
    for clip in (5, 10, 20, np.inf):
        cmp(f"k{k} clip{clip}", (f"k{k}c{clip}", dict(k=k, clip=clip)), T14M, fbs=(1,))
for s in ("demean", "daymean", "shuffle"):
    cmp(f"k0.5c10 {s}", (f"s{s}", dict(k=0.5, clip=10, s=s)), T14M, fbs=(1,))
print("== (d) tail at 180MW fb1")
for key in (NAT, CAND, T14M):
    d = run(key[0], 3.0, 1, **key[1])
    cum = d.cumsum(); dd = (cum - cum.cummax()).min()
    print(f"{key[0]:8} total {d.sum()/1e3:,.0f}k worstday {d.min()/1e3:+.0f}k worst5 {d.rolling(5).sum().min()/1e3:+.0f}k maxDD {dd/1e3:+.0f}k")
print("== (e) recency 180MW fb1 last30 totals")
K25 = ("k0.25c10", dict(k=0.25, clip=10))
for key in (NAT, T14, T14M, K25, CAND):
    d = run(key[0], 3.0, 1, **key[1])
    print(f"{key[0]:10} L30 {d.iloc[-30:].sum()/1e3:+.0f}k L60 {d.iloc[-60:].sum()/1e3:+.0f}k")
for sc in (1.0, 3.0):
    d = run("cand", sc, 1) - run("native", sc, 1)
    r = d.rolling(30).sum()
    print(f"{int(60*sc)}MW cand-native rolling30 min {r.min()/1e3:+.0f}k at {r.idxmin()} frac<0 {(r<0).mean():.2f}")
