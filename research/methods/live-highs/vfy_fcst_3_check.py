from quick import G, grade, make_book
import numpy as np
u = (G.wind_std.fillna(0) + G.solar_std.fillna(0))
base = u.rolling(720, min_periods=48).median().shift(24)
base = base.fillna(u.expanding().median().shift(1)).bfill()   # avoid future bfill beyond first row
r = np.clip((u / base.replace(0, np.nan)).fillna(1.0).to_numpy(), 0.5, 2.0)
print("r stats", np.nanmean(r), np.percentile(r,[10,50,90]), "mean r^.5", np.mean(r**0.5))
s = G.s_blend.to_numpy()
for a in [0.25, 0.5, 0.75, 1.0]:
    grade(f"vfy3 a={a}", lambda sc, a=a: make_book(sc, s=s*r**a))
c = float(np.mean(r**0.5))
grade(f"vfy3 control const x{c:.3f}", lambda sc: make_book(sc, s=s*c))
