"""v2 skeptic: independent rebuild of pred2 (day-level ridge) and stress tests vs native V3 and vs hourly S_hat."""
import warnings; warnings.filterwarnings("ignore")
import sys, time
import numpy as np, pandas as pd
from harness import load, evaluate, FEEDBACK
from harness2 import load2, rule_book, native_book2, deployed_s_hat

t0 = time.time()
_, _, m = load()
hours, residual = load2()
day = hours.index.normalize()
REC = pd.Timestamp("2026-05-26", tz="UTC")

# Rebuild features from gate forecasts independently of the original fit.
WW = np.array([0.665, 0.212, 0.053, 0.070]); SW = np.array([0.368, 0.070, 0.374, 0.188])
lf = m[[f"load_forecaster_{i}" for i in range(1, 5)]].to_numpy()
wf = m[[f"wind_forecaster_{i}" for i in range(1, 5)]].to_numpy()
sf = m[[f"solar_forecaster_{i}" for i in range(1, 5)]].to_numpy()
Lm, Wm, Sm = lf.mean(1), wf @ WW, sf @ SW
R = Lm - Wm - Sm
X = pd.DataFrame(index=m.index)
for i in range(4):
    X[f"dL{i}"] = lf[:, i] - Lm; X[f"dW{i}"] = wf[:, i] - Wm; X[f"dS{i}"] = sf[:, i] - Sm
X["wlev"] = Wm / m.wind_installed_mw.to_numpy(); X["slev"] = Sm / m.solar_installed_mw.to_numpy()
X["util"] = R / m.thermal_announced_mw.to_numpy()
di = m.index.normalize(); hr = m.index.hour
F = X.groupby(di).mean().add_suffix("_d")
for b, (lo, hi) in {"n": (0, 7), "m": (8, 15), "e": (16, 23)}.items():
    k = (hr >= lo) & (hr <= hi)
    F = F.join(X[k].groupby(di[k]).mean().add_suffix(f"_{b}"))
F["R_d"] = pd.Series(R, m.index).groupby(di).mean() / 1e4
F["dRsum_d"] = (X[[f"dL{i}" for i in range(4)]].sum(1) - X[[f"dW{i}" for i in range(4)]].sum(1)
                - X[[f"dS{i}" for i in range(4)]].sum(1)).groupby(di).mean()
for d in range(7):
    F[f"dow_{d}"] = (F.index.dayofweek == d).astype(float)
F = F.fillna(0.0)
sp_m = (m.settlement - m.day_ahead)
yd = sp_m.clip(-150, 150).groupby(di).mean()
yd[sp_m.groupby(di).count() < 20] = np.nan
print("features", F.shape[1], "days", len(F), f"{time.time()-t0:.0f}s", flush=True)


def wf(alpha=10.0, freq="M", target=yd):
    """Expanding walk-forward; train days < period start - 1 day (labels fully released by the gate of the first test day)."""
    pred = pd.Series(np.nan, index=F.index)
    per = F.index.tz_localize(None).to_period(freq)
    first = F.index[0] + pd.Timedelta(days=90)
    for p in per.unique():
        start = p.start_time.tz_localize("UTC")
        if start < first:
            continue
        tr = (F.index < start - pd.Timedelta(days=1)) & target.reindex(F.index).notna().to_numpy()
        te = per == p
        A = F[tr].to_numpy(); yy = target.reindex(F.index)[tr].to_numpy()
        mu, sd = A.mean(0), A.std(0) + 1e-9
        Z = (A - mu) / sd; ym = yy.mean()
        beta = np.linalg.solve(Z.T @ Z + alpha * np.eye(Z.shape[1]), Z.T @ (yy - ym))
        pred[te] = ((F[te].to_numpy() - mu) / sd) @ beta + ym
    return pred


wf_s = pd.read_parquet("s_hat.parquet").s_hat.reindex(hours.index)
s1 = np.where(wf_s.notna(), wf_s, deployed_s_hat(hours))
s1dev = s1 - pd.Series(s1, hours.index).groupby(day).transform("mean").to_numpy()
# profile as in pred2_search: base_s from s_hat.parquet fillna(0)
b0 = wf_s.fillna(0.0).to_numpy()
b0dev = b0 - pd.Series(b0, hours.index).groupby(day).transform("mean").to_numpy()


def to_hours(pday):
    v = pday.reindex(day).to_numpy()
    s = v + b0dev
    return np.where(np.isnan(v), s1, s)  # fall back to S_hat as directional.py does


saved = pd.read_parquet("pred2_s_hat.parquet").s_hat.reindex(hours.index)
p_saved = np.where(saved.notna(), saved, s1)
P = {a: wf(a) for a in (3.0, 10.0, 30.0, 100.0)}
P["w10"] = wf(10.0, "W")
mine = to_hours(P[10.0])
print(f"corr rebuild vs saved {np.corrcoef(mine, p_saved)[0,1]:.4f} max|diff| {np.nanmax(np.abs(mine-p_saved)):.3f} "
      f"saved NaN hours in dataset2 {int(saved.isna().sum())}/{len(saved)}", flush=True)
sp = hours.spread.to_numpy()
for nm, s in (("S_hat", s1), ("pred2 rebuild", mine)):
    e = np.sign(s) * sp
    print(f"{nm}: corr {np.corrcoef(s, sp)[0,1]:.3f} E[sign*spread] {e.mean():.2f} quarters "
          f"{np.round([x.mean() for x in np.array_split(e, 4)], 2)}", flush=True)

# placebo: shuffle day predictions across days (keep profile)
rng = np.random.default_rng(0)
pd10 = P[10.0].dropna()
shuf = pd.Series(rng.permutation(pd10.to_numpy()), pd10.index)

BASE = {}
for sc in (1.0, 3.0):
    for fb in (1, 2):
        BASE[(sc, fb)] = evaluate(hours, residual, native_book2(hours, sc), feedback=fb * FEEDBACK, native_scale=sc).pnl.groupby(day).sum()
print(f"base done {time.time()-t0:.0f}s", flush=True)
DAILY = {}


def tt(d):
    return d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))


def run(label, s, k=0.5, clip=10.0, fb2=True):
    out = []
    for sc in (1.0, 3.0):
        d = evaluate(hours, residual, rule_book(hours, s, k=k, clip=clip, scale=sc), native_scale=sc).pnl.groupby(day).sum() - BASE[(sc, 1)]
        DAILY[(label, sc)] = d
        h = "/".join(f"{x.sum()/1e3:+.0f}" for x in np.array_split(d, 2))
        q = "/".join(f"{x.sum()/1e3:+.0f}" for x in np.array_split(d, 4))
        drop3 = d.sum() - d.nlargest(3).sum()
        s_ = f"{int(60*sc)}MW d {d.sum()/1e3:+,.0f}k t {tt(d):+.2f} H {h} Q {q} L60 {d.iloc[-60:].sum()/1e3:+.0f} rec {d[d.index >= REC].sum()/1e3:+.0f} -top3 {drop3/1e3:+.0f}"
        if fb2:
            d2 = evaluate(hours, residual, rule_book(hours, s, k=k, clip=clip, scale=sc), feedback=2 * FEEDBACK, native_scale=sc).pnl.groupby(day).sum() - BASE[(sc, 2)]
            s_ += f" fb2 {d2.sum()/1e3:+,.0f}k"
        out.append(s_)
    print(f"{label:22} " + " | ".join(out), flush=True)


if __name__ == "__main__":
    for kc in ((0.5, 10.0), (1.0, 20.0)):
        k, c = kc
        run(f"S_hat k{k:g} c{c:g}", s1, k, c)
        run(f"saved pred2 k{k:g} c{c:g}", p_saved, k, c)
        run(f"rebuild a10 k{k:g} c{c:g}", mine, k, c)
    run("placebo shuffled k.5", to_hours(shuf), fb2=False)
    for a in (3.0, 30.0, 100.0):
        run(f"rebuild a{a:g} k.5", to_hours(P[a]), fb2=False)
    run("weekly a10 k.5", to_hours(P["w10"]), fb2=False)
    # paired: pred2 vs S_hat
    for kc in ("k0.5 c10", "k1 c20"):
        for sc in (1.0, 3.0):
            d = DAILY[(f"rebuild a10 {kc}", sc)] - DAILY[(f"S_hat {kc}", sc)]
            h = "/".join(f"{x.sum()/1e3:+.0f}(t{tt(x):+.1f})" for x in np.array_split(d, 2))
            q = "/".join(f"{x.sum()/1e3:+.0f}" for x in np.array_split(d, 4))
            print(f"PAIRED pred2-S_hat {kc} {int(60*sc)}MW: {d.sum()/1e3:+.0f}k t {tt(d):+.2f} halves {h} Q {q} rec {d[d.index>=REC].sum()/1e3:+.0f}", flush=True)
    print(f"done {time.time()-t0:.0f}s")
