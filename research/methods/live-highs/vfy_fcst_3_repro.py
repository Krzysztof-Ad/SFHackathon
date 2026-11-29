from quick import G, grade, make_book
import numpy as np
u = G.wind_std.fillna(0) + G.solar_std.fillna(0)
b0 = u.rolling(720, min_periods=48).median().shift(24)
print("chron", G.index.is_monotonic_increasing, "nan base", int(b0.isna().sum()), "zero base", int((b0==0).sum()), len(G))
base = b0.bfill()
r = np.clip((u / base.replace(0, np.nan)).fillna(1.0).to_numpy(), 0.5, 2.0)
s = G.s_blend.to_numpy()
grade("vfy3 tester-exact a=0.5", lambda sc: make_book(sc, s=s*r**0.5))
