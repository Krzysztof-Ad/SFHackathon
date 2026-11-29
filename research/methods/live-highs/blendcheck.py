import numpy as np
from quick import G, make_book, grade, blend_with_day
grade("blend_with_day(s_hourly) == live?", lambda sc: make_book(sc, s=blend_with_day(G.s_hourly.to_numpy())), save=False)
