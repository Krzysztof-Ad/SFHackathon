"""pred2 final: alpha check for the day-level block ridge (+ baseline hour profile) and save its walk-forward S_hat."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
import pred2_search as S
for a in (3.0, 30.0):
    S.grade(f"dmean+blocks a{a:g} +prof", S.to_hours(S.wf_daily(S.F, S.yd, a), True))
s = S.to_hours(S.wf_daily(S.F, S.yd, 10.0), True)
pd.DataFrame({"s_hat": s}, index=S.hours.index).rename_axis("delivery_utc").to_parquet("pred2_s_hat.parquet")
print("saved", len(s), "features:", list(S.F.columns)[:5], len(S.F.columns))
