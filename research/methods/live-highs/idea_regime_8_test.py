"""Regime 8: downsize sells in night hours and buys in the morning ramp, per hour group.

Base: sell MW x0.5 in night (0-4 UTC) and ramp (5-8 UTC) hours.
Alt A: no night sells (night sv x0), other hours untouched.
Alt B: ramp and evening (17-20 UTC) sells x0.5, night buys x0.7.
Only G hour column is used for decisions; no outcomes are read.
"""
import numpy as np
from quick import G, live_book, grade

h = G.hour.to_numpy()
night = (h >= 0) & (h <= 4)
ramp = (h >= 5) & (h <= 8)
eve = (h >= 17) & (h <= 20)


def base_book(scale):
    bid, bv, ask, sv = live_book(scale)
    bid, bv, ask, sv = np.array(bid, float), np.array(bv, float), np.array(ask, float), np.array(sv, float)
    sv[night] *= 0.5
    sv[ramp] *= 0.5
    return bid, bv, ask, sv


def alt_a_book(scale):
    bid, bv, ask, sv = live_book(scale)
    bid, bv, ask, sv = np.array(bid, float), np.array(bv, float), np.array(ask, float), np.array(sv, float)
    sv[night] *= 0.0
    return bid, bv, ask, sv


def alt_b_book(scale):
    bid, bv, ask, sv = live_book(scale)
    bid, bv, ask, sv = np.array(bid, float), np.array(bv, float), np.array(ask, float), np.array(sv, float)
    sv[ramp | eve] *= 0.5
    bv[night] *= 0.7
    return bid, bv, ask, sv


grade("regime8: base (night sells x0.5, ramp sells x0.5)", base_book)
grade("regime8: alt A (no night sells)", alt_a_book)
grade("regime8: alt B (ramp+eve sells x0.5, night buys x0.7)", alt_b_book)
