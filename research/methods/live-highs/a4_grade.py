import sys, numpy as np, pandas as pd
from quick import G, make_book, grade, blend_with_day
P = pd.read_pickle("a4_preds.pkl")
grade("a4 sanity G.s_hourly", lambda sc: make_book(sc, s=blend_with_day(G.s_hourly)), save=False)
for k in sys.argv[1:]:
    s = P[k].to_numpy()
    grade("a4 "+k, lambda sc: make_book(sc, s=blend_with_day(s)))
