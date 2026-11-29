"""Walk-forward check: fade only the crowd's trades that carry no physical information (hour pattern, solar disagreement)."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
import crowd_model as M
D, G, new_days = M.D, list(M.GROUPS), M.new_days
c = lambda a, b: np.corrcoef(a, b)[0, 1]  # noqa: E731
rows_all = []
for d in new_days[15:]:
    cut = d - pd.Timedelta(days=1)
    cr = D[(D.index >= M.START_180) & (D.index < cut)]
    A = cr[G].to_numpy(); A = A - A.mean(0)
    g, *_ = np.linalg.lstsq(A, cr.resid.clip(-120, 120).to_numpy() - cr.resid.clip(-120, 120).mean(), rcond=None)
    # physical value of each group on the long history (slope of phys on the group, jointly)
    tr = D[D.index < cut]; B = tr[G].to_numpy(); B = B - B.mean(0)
    p, *_ = np.linalg.lstsq(B, tr.phys.clip(-150, 150).to_numpy() - tr.phys.clip(-150, 150).mean(), rcond=None)
    r = D[D.index.normalize() == d]
    rec = {"spread": r.spread, "phys": r.phys, "resid": r.resid}
    for j, name in enumerate(G):
        rec[f"crowd_{name}"] = g[j] * (r[name] - cr[name].mean()); rec[f"phys_{name}"] = p[j] * (r[name] - tr[name].mean())
    rows_all.append(pd.DataFrame(rec, index=r.index))
P = pd.concat(rows_all); n = len(P) // 2
print(f"{P.index.normalize().nunique()} walk-forward days; last crowd slopes {dict(zip(G, np.round(g, 2)))}; physical slopes {dict(zip(G, np.round(p, 2)))}")
combos = {
    "fade hours": P.crowd_hours, "fade solar_dis": P.crowd_solar_dis, "fade hours+solar": P.crowd_hours + P.crowd_solar_dis,
    "fade hours+solar+levels": P.crowd_hours + P.crowd_solar_dis + P.crowd_levels,
    "net of all groups (phys+crowd)": sum(P[f"crowd_{x}"] + P[f"phys_{x}"] for x in G),
    "net hours+solar+levels": sum(P[f"crowd_{x}"] + P[f"phys_{x}"] for x in ("hours", "solar_dis", "levels")),
    "wind only net": P.crowd_wind_dis + P.phys_wind_dis, "wind phys only": P.phys_wind_dis,
}
for name, s in combos.items():
    dm = pd.DataFrame({"s": s, "y": P.spread}).groupby(P.index.normalize()).mean()
    print(f"{name:32} sd {s.std():5.1f} corr hourly {c(s, P.spread):+.3f} (halves {c(s[:n], P.spread[:n]):+.3f} / {c(s[n:], P.spread[n:]):+.3f}) daily {c(dm.s, dm.y):+.2f} "
          f"E[sign*spread] {(np.sign(s) * P.spread).mean():+.1f} | within-day corr {c(s - s.groupby(P.index.normalize()).transform('mean'), P.spread - P.spread.groupby(P.index.normalize()).transform('mean')):+.3f}")
P.to_pickle("crowd_fade_wf.pkl")
