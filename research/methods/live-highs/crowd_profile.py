"""Adaptive crowd profile: trailing hour-of-day mean of the non-physical spread residual as a center shift.

resid = spread - B_R * (realised residual-load error) - B_T * (thermal available - announced). The physical
part is ~90% of the spread's variance, so a trailing mean of resid by hour is a low-noise estimate of what the
teams' aggregate position does to settlement. Point-in-time: only days <= D-2 enter the mean for day D.
"""
import json, sqlite3, sys, warnings
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
from harness import LEDGER

B_R, B_T = 0.0178, -0.0095
W = np.array([0.665, 0.212, 0.053, 0.070]); S = np.array([0.368, 0.070, 0.374, 0.188])


def residual_frame():
    """Return hourly frame with spread, physical part and resid for every released live hour."""
    db = sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True)
    m = pd.read_sql("SELECT delivery_utc, day_ahead, settlement, demand_mw, wind_mw, solar_mw, thermal_available_mw, outlook_json "
                    "FROM live_market WHERE realised_available=1 AND voided_by IS NULL ORDER BY delivery_utc", db)
    m["t"] = pd.to_datetime(m.delivery_utc, utc=True); m = m.set_index("t")
    o = pd.DataFrame([json.loads(j) for j in m.outlook_json], index=m.index)
    eR = (m.demand_mw - o[[f"load_forecaster_{i}" for i in range(1, 5)]].mean(1)) \
        - (m.wind_mw - o[[f"wind_forecaster_{i}" for i in range(1, 5)]].to_numpy() @ W) \
        - (m.solar_mw - o[[f"solar_forecaster_{i}" for i in range(1, 5)]].to_numpy() @ S)
    eT = m.thermal_available_mw - o.thermal_announced_mw
    out = pd.DataFrame({"spread": m.settlement - m.day_ahead, "phys": B_R * eR + B_T * eT})
    out["resid"] = out.spread - out.phys
    return out.dropna()


def trailing_profile(series, halflife_days=15.0, lag_days=2, min_days=5):
    """EWMA across days of a per-hour series, by hour of day, using days <= D - lag_days for day D."""
    wide = series.groupby([series.index.normalize(), series.index.hour]).mean().unstack()
    cal = pd.date_range(wide.index.min(), wide.index.max() + pd.Timedelta(days=lag_days + 1), freq="D")
    prof = wide.reindex(cal).ewm(halflife=halflife_days, min_periods=min_days, ignore_na=True).mean().shift(lag_days)
    return prof  # index day, columns hour


if __name__ == "__main__":
    R = residual_frame()
    new = R[R.index >= "2026-11-23"]
    print(f"180 MW days {new.index.normalize().nunique()}: mean spread {new.spread.mean():+.1f}, mean physical part {new.phys.mean():+.1f}, mean resid {new.resid.mean():+.1f}; "
          f"resid sd {new.resid.std():.1f} vs spread sd {new.spread.std():.1f}")
    d = new.resid.groupby(new.index.normalize()).mean()
    print(f"daily mean resid: mean {d.mean():+.1f} sd {d.std():.1f} t {d.mean() / (d.std() / np.sqrt(len(d))):+.1f}; days: " + " ".join(f"{v:+.0f}" for v in d))
    a = new.resid.groupby(new.index.hour).mean(); se = new.resid.groupby(new.index.hour).std() / np.sqrt(new.resid.groupby(new.index.hour).count())
    old = R[(R.index >= "2026-08-01") & (R.index < "2026-11-23")]; b = old.resid.groupby(old.index.hour).mean()
    print("hour        :", " ".join(f"{h:>4d}" for h in range(24)))
    print("resid 180 MW:", " ".join(f"{v:>+4.0f}" for v in a))
    print("   s.e.     :", " ".join(f"{v:>4.0f}" for v in se))
    print("resid 60 MW :", " ".join(f"{v:>+4.0f}" for v in b), f"(mean {old.resid.mean():+.1f})")
    if "grade" in sys.argv:
        from quick import G, make_book, grade
        day = G.index.normalize(); hour = G.index.hour
        s_ser = pd.Series(G.s_blend.to_numpy(), index=G.index)
        for hl in (10.0, 30.0):
            pa = trailing_profile(R.resid, hl)
            pb = trailing_profile((R.resid - s_ser.reindex(R.index)).dropna(), hl)
            for name, prof in (("resid", pa), ("resid - forecast", pb)):
                look = prof.stack(); look.index.names = ["d", "h"]
                shift = pd.Series([look.get((d_, h_), np.nan) for d_, h_ in zip(day, hour)], index=G.index).fillna(0.0).to_numpy()
                for lam in (0.5, 1.0):
                    grade(f"crowd {name} hl{hl:g} lam{lam}", lambda sc, sh=shift, lam=lam: make_book(sc, center_shift=lam * np.clip(sh, -25, 25)), save=False)
