"""f3: day-level feature additions to pred2 (thermal, calendar, trailing errors), graded paired vs pred2."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
import pred2_search as S
import physical_tilt as P

m, F, yd, hours, day_h = P.m, S.F, S.yd, S.hours, S.day_h
dayi = m.index.normalize()
hr = m.index.hour
D = F.index
def lag(s, k):  # value of daily series at D-k (calendar days)
    return s.reindex(D - pd.Timedelta(days=k)).to_numpy()
def trail(s, k0, n):  # mean over D-k0 .. D-k0-n+1
    return np.nanmean(np.column_stack([lag(s, k0 + i) for i in range(n)]), 1)

blk = pd.cut(hr, [-1, 7, 15, 23], labels=["n", "m", "e"])
TA = m.thermal_announced_mw / 1e4
TAd = TA.groupby(dayi).mean()
T = pd.DataFrame(index=D)
T["TA_d"] = TAd.reindex(D)
for b in "nme":
    T[f"TA_{b}"] = TA[blk == b].groupby(dayi[blk == b]).mean().reindex(D)
T["dTA1"] = T.TA_d - lag(TAd, 1); T["dTA7"] = T.TA_d - trail(TAd, 1, 7)
ud = F.util_d
T["dutil1"] = ud - lag(ud, 1); T["dutil7"] = ud - trail(ud, 1, 7)
gap = (m.thermal_available_mw - m.thermal_announced_mw) / 1e3
gapm = gap[hr < 12].groupby(dayi[hr < 12]).mean(); gapd = gap.groupby(dayi).mean()
T["gap1m"] = lag(gapm, 1); T["gap_tr7"] = trail(gapd, 2, 7)
T = T.fillna(0.0)

C = pd.DataFrame(index=D)
doy = D.dayofyear.to_numpy() / 365.25 * 2 * np.pi
for k in (1, 2):
    C[f"sin{k}"] = np.sin(k * doy); C[f"cos{k}"] = np.cos(k * doy)
C["wkend"] = (D.dayofweek >= 5).astype(float)
for v in ("slev_d", "wlev_d", "util_d"):
    C[f"{v}_cos"] = F[v] * C.cos1; C[f"{v}_sin"] = F[v] * C.sin1

E = pd.DataFrame(index=D)
full = m.groupby(dayi)[["eL", "eW", "eS", "eR", "spread"]].mean()
morn = m[hr < 12].groupby(dayi[hr < 12])[["eL", "eW", "eS", "eR", "spread"]].mean()
for c in ["eL", "eW", "eS", "eR", "spread"]:
    sc = 1e3 if c != "spread" else 1.0
    E[f"tr7_{c}"] = trail(full[c], 2, 7) / sc
    E[f"m1_{c}"] = lag(morn[c], 1) / sc
E = E.fillna(0.0)

p2 = pd.read_parquet("pred2_s_hat.parquet").s_hat.reindex(hours.index).fillna(0.0).to_numpy()
REC = pd.Timestamp("2026-05-26", tz="UTC")
ref = {(sc, fb): S.daily_d(p2, sc, fb) for sc in (1.0, 3.0) for fb in (1, 2)}
sp = hours.spread.to_numpy(); spd = hours.spread.groupby(day_h).mean()

def grade(label, s, dpred=None):
    s = np.nan_to_num(np.asarray(s, float))
    ch = np.corrcoef(s, sp)[0, 1]
    cd = np.corrcoef(pd.Series(s, hours.index).groupby(day_h).mean(), spd)[0, 1]
    txt = []
    for sc in (1.0, 3.0):
        d = S.daily_d(s, sc, 1) - ref[(sc, 1)]
        t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
        h1, h2 = [x.sum() for x in np.array_split(d, 2)]
        d2 = (S.daily_d(s, sc, 2) - ref[(sc, 2)]).sum()
        txt.append(f"{int(60*sc)}MW d {d.sum()/1e3:+5.0f}k t {t:+.2f} H {h1/1e3:+.0f}/{h2/1e3:+.0f} rec {d[d.index>=REC].sum()/1e3:+.0f} fb2 {d2/1e3:+.0f}")
    print(f"{label:28} ch {ch:.3f} cd {cd:.3f} | " + " | ".join(txt), flush=True)

if __name__ == "__main__":
    import sys
    grade("pred2 (ref, d=0)", p2)
    sets = {"thermal": T, "calendar": C, "errors": E, "therm+cal": T.join(C), "all3": T.join(C).join(E)}
    keep = {}
    for name, X in sets.items():
        Fm = F.join(X)
        for a in (10.0, 30.0):
            v = S.wf_daily(Fm, yd, a)
            keep[f"{name} a{a:g}"] = v
            ok = v.notna() & yd.notna()
            grade(f"{name} a{a:g} [dcorr_y {np.corrcoef(v[ok], yd[ok])[0,1]:.3f}]", S.to_hours(v, True))
    pd.to_pickle(keep, "f3_variants.pkl")
