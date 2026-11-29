"""f3: small targeted additions (thermal gap, TA changes) to pred2 features."""
import numpy as np, pandas as pd
from f3_search import S, F, yd, T, E, grade
v0 = S.wf_daily(F, yd, 10.0); ok = v0.notna() & yd.notna()
print("pred2 dcorr_y", round(np.corrcoef(v0[ok], yd[ok])[0, 1], 3))
for name, cols in (("gap", ["gap1m", "gap_tr7"]), ("gap+dTA", ["gap1m", "gap_tr7", "dTA1", "dTA7"]),
                   ("TA level", ["TA_d", "TA_n", "TA_m", "TA_e"])):
    v = S.wf_daily(F.join(T[cols]), yd, 10.0); ok = v.notna() & yd.notna()
    grade(f"{name} [dcorr_y {np.corrcoef(v[ok], yd[ok])[0,1]:.3f}]", S.to_hours(v, True))
v = S.wf_daily(F.join(E[["m1_spread", "tr7_spread"]]), yd, 10.0); ok = v.notna() & yd.notna()
grade(f"lag spread [dcorr_y {np.corrcoef(v[ok], yd[ok])[0,1]:.3f}]", S.to_hours(v, True))
