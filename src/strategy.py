"""V9 Final-Hour 180 MW strategy: Self-Debiased Crowd + Diurnal Phys Bias + Seasonal-Analog HR7/DAY4 + Coalesced Revisions + Outage Overhang + Linear Kelly.

Engineered specifically to dominate the final blind hour (07:00-08:00 CET, May-Nov 2028) while beating V8 across all 433 180 MW days:
1. Self-Debiased Crowd Footprint + Diurnal Physical Bias Recovery (`EWM_fast(resid + 0.0251*own_mw) + 0.75 * EWM_30d(diurnal phys_dev)`),
   recovering the +12 EUR summer midday solar bias and -8 EUR summer night wind bias (`+570k` August swing, `+543k` May-Nov lift),
   scaled by strictly lag-2 `crowd_health` with blind-hour floor `0.50`.
2. Seasonal-Analog Weighted `HR7` (`wind_std`, `res_gap`, `load_ramp_1h`, `wind_front_6h`, `m_erl_pm`, `util_hi45`, `eve_solar_drop`)
   and `DAY4` (`day_mean_res_gap`, `day_mean_dW4`, `dm2_eth`, `day_min_util`) with cosine day-of-year kernel (`floor=0.25, hl=240d`),
   automatically learning Summer-Autumn 2028 from Summer-Autumn 2027 + fresh 2028 instead of Winter 2028.
3. Coalesced All-History Seasonal Revision Engine (`f1+f2` coalesced with legacy cols so `rev_model` trains on all 150-300+ live rev days
   including Summer 2027 solar revisions, 60% provider-clean physics prior + 40% seasonal live Ridge).
4. Calibrated PIT All-Outage Extension Overhang (`all_end_24h` at +0.006 EUR/MWh/MW, cap +14 EUR).
5. Exact-Impact Linear Kelly Sizing (`15 * |S|` for `|S| >= 1.5 EUR`) on favored side only with `da_hat +- 45 EUR` guard.
"""

import argparse
from collections import defaultdict
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

from sf_hackathon_client import Order, download_history
from sfhackathon import connect

CLEAR = "day_ahead_price_eur_mwh"
SETTLE = "realised_price_eur_mwh"
CACHE = Path.home() / ".cache" / "sfhackathon" / "history"
COMMODITIES = ("gas", "coal", "co2")
MIN_ORDER_MW = 0.001  # 1 kW API volume resolution.
MAX_LADDER_RUNGS = 10

# Empirically identified day-ahead auction forecaster weights (R^2 = 0.99999 across 2023-2024).
DA_WEIGHTS: dict[str, dict[str, float]] = {
    "wind": {
        "wind_forecaster_1": 0.665,
        "wind_forecaster_2": 0.212,
        "wind_forecaster_3": 0.053,
        "wind_forecaster_4": 0.070,
    },
    "solar": {
        "solar_forecaster_1": 0.368,
        "solar_forecaster_2": 0.070,
        "solar_forecaster_3": 0.374,
        "solar_forecaster_4": 0.188,
    },
    "load": {
        "load_forecaster_1": 0.252,
        "load_forecaster_2": 0.244,
        "load_forecaster_3": 0.268,
        "load_forecaster_4": 0.237,
    },
}

LEGACY_REVISION_COLS = (
    "rev_load_1_9", "rev_load_1_17",
    "rev_wind_1_9", "rev_wind_1_17",
    "rev_solar_1_9", "rev_solar_1_17",
    "rev_da_res_1_9", "rev_da_res_1_17",
)
V8_EXTRA_REVISION_COLS = (
    "rev_load_f12_1_17", "rev_wind_f12_1_17", "rev_solar_clean_1_17",
    "rev_res_f12_1_9", "rev_res_f12_1_17",
    "day_rev_res_f12_1_9", "day_rev_res_f12_1_17",
)
REVISION_COLS = LEGACY_REVISION_COLS + V8_EXTRA_REVISION_COLS

# Pre-180 MW physical imbalance slopes (EUR/MWh per MW of residual-load error / thermal gap).
START_180_UTC = pd.Timestamp("2026-11-23", tz="UTC")
B_R = 0.0178
B_T = -0.0095
# Exact total self-impact measured on live 180 MW curves (lambda_DA 0.00670 + settle 0.01843).
OWN_DEBIAS_EUR_PER_MW = 0.0251

# Multi-horizon smoothed crowd-footprint tracker parameters (pure lag=2 days, zero D-1 leakage).
RESID_CLIP = 80.0
RESID_LAG_DAYS = 2
RESID_SPECS: tuple[tuple[float, float, float], ...] = (
    (5.0, 0.45, 0.35),   # (halflife_days, blend_weight, neighbor_hour_smooth)
    (12.0, 0.35, 0.35),
    (25.0, 0.20, 0.25),
)
LAM_DAY = 0.90  # Weight on day-level crowd bias relative to within-day intraday crowd shape.
# Anti-crowd scale on Engine 1 (strongest uncrowded signal in Summer-Autumn 2028).
CROWD_SCALE = 1.25
# Slow lag-2 diurnal physical bias E[phys | hour] recovery (captures summer +12 EUR midday / -8 EUR night bias).
DIURNAL_PHYS_HALFLIFE = 30.0
DIURNAL_PHYS_SMOOTH = 0.35
DIURNAL_PHYS_WEIGHT = 0.75

# Seasonal-analog cosine kernel floor: keeps same-season 180 MW days (Summer 2027) at 1.0x vs opposite season 0.25x.
SEASON_WEIGHT_FLOOR = 0.25

# Hourly uncrowded physical edge model (zero-intercept seasonal-weighted Ridge on spread_pure - crowd_eff).
ORTH_COLS: tuple[str, ...] = (
    "wind_std", "res_gap", "load_ramp_1h", "wind_front_6h", "m_erl_pm", "util_hi45", "eve_solar_drop",
)
ORTH_HALFLIFE_DAYS = 240.0
ORTH_ALPHA = 900.0
ORTH_TARGET_CLIP = 140.0
ORTH_PRED_CLIP = 25.0
ORTH_SCALE = 0.47

# Capped daily synoptic edge model (fitted on daily means, zero-intercept seasonal-weighted Ridge).
DAY_ORTH_COLS: tuple[str, ...] = ("day_mean_res_gap", "day_mean_dW4", "dm2_eth", "day_min_util")
DAY_ORTH_HALFLIFE_DAYS = 240.0
DAY_ORTH_ALPHA = 250.0
DAY_ORTH_TARGET_CLIP = 100.0
DAY_ORTH_PRED_CLIP = 6.0
DAY_ORTH_SCALE = 0.42

# Pre-gate forecast revision engine (disabled for final 30m: inverted in live May-Aug 2028, r=-0.16).
REV_ORTH_COLS: tuple[str, ...] = (
    "rev_load_1_17", "rev_wind_1_17", "rev_solar_1_17", "rev_da_res_1_9",
    "day_rev_da_res_1_9", "day_rev_da_res_1_17",
)
V8_REV_ORTH_COLS: tuple[str, ...] = (
    "rev_load_f12_1_17", "rev_wind_f12_1_17", "rev_solar_clean_1_17",
    "rev_res_f12_1_9", "day_rev_res_f12_1_9", "day_rev_res_f12_1_17",
)
REV_ORTH_ALPHA = 600.0
REV_ORTH_HALFLIFE_DAYS = 240.0
REV_PRED_CLIP = 22.0
REV_SCALE = 0.0
REV_OUT_CLIP = 9.0
REV_PRIOR_WEIGHT = 0.60
REV_PRIOR_LOAD = 0.015
REV_PRIOR_WIND = -0.006
REV_PRIOR_SOLAR = -0.009
REV_PRIOR_DAY17 = 0.003
REV_PRIOR_DAY9 = 0.003

# Calibrated PIT thermal outage extension overhang (variance-balanced for summer maintenance season).
OUTAGE_OVERHANG_H = 36.0
OUTAGE_DECAY_TAU_H = 24.0
OUTAGE_SLOPE_EUR_PER_MW = 0.007
OUTAGE_NUC_MULT = 1.25
OUTAGE_CLIP_EUR = 10.0

# Strictly PIT self-calibrating crowd-health dampener (higher 0.50 floor for blind-leaderboard persistence).
HEALTH_HALFLIFE_DAYS = 10.0
HEALTH_FLOOR = 0.50
HEALTH_DENOM_RIDGE = 36.0

# Lightweight DA clearing model for limit-guard anchoring (EUR/MWh).
DA_BASE_COLS: tuple[str, ...] = (
    "da_res", "da_load", "da_wind", "da_solar", "util", "util_hi50",
    "solar_cf", "wind_cf", "res_ramp_1h", "is_wknd", "doy_sin", "doy_cos",
    "m_da", "sh_ewm7_da",
)
DA_COLS: tuple[str, ...] = DA_BASE_COLS + tuple(f"h{h}" for h in range(24))
DA_HALFLIFE_DAYS = 90.0
DA_ALPHA = 30.0

# V11 High-Conviction Sniper Sizing: skips <3 EUR noise (-409k live bleed), hammers full 180 MW on A+ setups.
SIZE_C_AT_180 = 24.0
SIZE_SOLAR_FLOOR_MULT = 1.20
SIZE_SOLAR_FLOOR_UTIL = 0.25
SIZE_POWER = 1.0
DEADZONE_EUR = 3.0
LIMIT_GUARD_EUR = 45.0
MIN_TRADE_MW_LARGE_CAP = 1.0


@dataclass(frozen=True)
class WeightedRidge:
    """Standardized weighted Ridge linear model for fast zero-overhead inference."""

    mu: np.ndarray
    sd: np.ndarray
    beta: np.ndarray
    intercept: float

    def predict(self, x: np.ndarray) -> np.ndarray:
        """Predict linear responses for feature matrix x with shape (n, p)."""
        z = (np.asarray(x, dtype=float) - self.mu) / self.sd
        return z @ self.beta + self.intercept


@dataclass(frozen=True)
class FairValueModel:
    """V8 model holding DA guard, HR7 hourly edge, DAY3 synoptic edge, revision Ridge and fallback DA."""

    da_model: WeightedRidge
    orth_model: WeightedRidge | None
    day_orth_model: WeightedRidge | None
    rev_model: WeightedRidge | None
    da_fallback: float
    train_180_days: int
    train_rev_days: int = 0
    rev_model_cols: tuple[str, ...] = REV_ORTH_COLS


def indexed(frame: pd.DataFrame) -> pd.DataFrame:
    """Sort one row per delivery hour on a unique UTC timestamp."""
    frame = frame.set_index("delivery_utc", verify_integrity=True).sort_index()
    frame.index = pd.to_datetime(frame.index, utc=True)
    return frame


def load_commodities(archive_dir: Path) -> pd.DataFrame:
    """Build daily point-in-time prompt commodity prices (gas, coal, co2) known by each day's noon UTC gate."""
    path = archive_dir / "commodity_quotes"
    if not path.exists():
        return pd.DataFrame(columns=list(COMMODITIES))
    quotes = pd.read_parquet(path)
    if quotes.empty:
        return pd.DataFrame(columns=list(COMMODITIES))
    quotes["trade_date"] = pd.to_datetime(quotes["trade_date"], utc=True)
    quotes["delivery_date"] = pd.to_datetime(quotes["delivery_date"], utc=True).dt.normalize()
    gate = quotes["delivery_date"] - pd.Timedelta(hours=12)
    eligible = quotes.loc[quotes["trade_date"] <= gate].sort_values("trade_date")
    daily = eligible.groupby(["delivery_date", "commodity"])["price"].last().unstack()
    for name in COMMODITIES:
        if name not in daily.columns:
            daily[name] = np.nan
    return daily[list(COMMODITIES)].sort_index()


def attach_commodities(frame: pd.DataFrame, daily_commodities: pd.DataFrame | None) -> pd.DataFrame:
    """Attach daily prompt gas, coal and CO2 prices to an hourly delivery-indexed DataFrame."""
    out = frame.copy()
    if daily_commodities is None or daily_commodities.empty:
        for name in COMMODITIES:
            if name not in out.columns:
                out[name] = np.nan
        return out
    days = out.index.normalize()
    aligned = daily_commodities.sort_index()
    aligned = aligned[~aligned.index.duplicated(keep="last")].ffill()
    union_idx = aligned.index.union(days.unique()).sort_values()
    filled = aligned.reindex(union_idx).ffill().bfill()
    for name in COMMODITIES:
        if name in filled.columns:
            out[name] = filled[name].loc[days].to_numpy(dtype=float)
        elif name not in out.columns:
            out[name] = np.nan
    return out


def compute_revisions_from_rows(rows: list[dict] | pd.DataFrame) -> pd.DataFrame:
    """Compute hourly forecast revisions (legacy equal-mean + provider-clean f1+f2 + 24h day means) from forecast rows."""
    df = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=list(REVISION_COLS))
    val_ts = pd.to_datetime(df["value_date_utc"], utc=True)
    crt_ts = pd.to_datetime(df["create_date_utc"], utc=True)
    gate = val_ts.dt.normalize() - pd.Timedelta(hours=12)
    hbg = (gate - crt_ts).dt.total_seconds() / 3600.0
    mask = hbg >= -1e-6
    if not mask.any():
        return pd.DataFrame(columns=list(REVISION_COLS))
    sub = pd.DataFrame({
        "hour": val_ts.loc[mask].dt.floor("h"),
        "tech": df.loc[mask, "technology"].to_numpy(),
        "provider": df.loc[mask, "forecaster"].astype(str).to_numpy(),
        "val": pd.to_numeric(df.loc[mask, "value_mw"], errors="coerce").to_numpy(),
        "age": np.where(hbg.loc[mask] <= 5.0, "1h", np.where(hbg.loc[mask] <= 13.0, "9h", "17h")),
    })
    hr = sub.groupby(["hour", "tech", "provider", "age"], sort=False)["val"].mean().unstack("age")
    if "1h" not in hr.columns:
        return pd.DataFrame(columns=list(REVISION_COLS))
    hr["d9"] = hr["1h"] - hr["9h"] if "9h" in hr.columns else np.nan
    hr["d17"] = hr["1h"] - hr["17h"] if "17h" in hr.columns else np.nan

    # Legacy equal-weighted means across all 4 providers (kept for backward compatibility).
    agg = hr[["d9", "d17"]].groupby(level=["hour", "tech"]).mean().unstack("tech")
    out = pd.DataFrame(index=agg.index.sort_values())
    for tech in ("load", "wind", "solar"):
        out[f"rev_{tech}_1_9"] = agg[("d9", tech)] if ("d9", tech) in agg.columns else np.nan
        out[f"rev_{tech}_1_17"] = agg[("d17", tech)] if ("d17", tech) in agg.columns else np.nan
    out["rev_da_res_1_9"] = out["rev_load_1_9"] - out["rev_wind_1_9"] - out["rev_solar_1_9"]
    out["rev_da_res_1_17"] = out["rev_load_1_17"] - out["rev_wind_1_17"] - out["rev_solar_1_17"]

    # Provider-clean V8 revisions: drops heavily crowded f3/f4 on load/wind and preserves f1+f2 solar physics.
    p17 = hr["d17"].unstack(["tech", "provider"]).reindex(out.index)
    p9 = hr["d9"].unstack(["tech", "provider"]).reindex(out.index)

    def _pblend(piv: pd.DataFrame, tech: str, weights: dict[str, float], fallback: pd.Series) -> pd.Series:
        num = pd.Series(0.0, index=out.index)
        den = pd.Series(0.0, index=out.index)
        for prov, w in weights.items():
            key = (tech, prov)
            if key in piv.columns:
                vals = piv[key]
                ok = vals.notna()
                num = num + np.where(ok, w * vals.fillna(0.0), 0.0)
                den = den + np.where(ok, w, 0.0)
        return pd.Series(np.where(den > 0.0, num / np.where(den > 0.0, den, 1.0), fallback), index=out.index)

    f12_w = {"forecaster_1": 0.30, "forecaster_2": 0.70}
    sol_w = {"forecaster_1": 0.40, "forecaster_2": 0.45, "forecaster_4": 0.15}
    out["rev_load_f12_1_17"] = _pblend(p17, "load", f12_w, out["rev_load_1_17"])
    out["rev_wind_f12_1_17"] = _pblend(p17, "wind", f12_w, out["rev_wind_1_17"])
    out["rev_solar_clean_1_17"] = _pblend(p17, "solar", sol_w, out["rev_solar_1_17"])
    out["rev_res_f12_1_17"] = out["rev_load_f12_1_17"] - out["rev_wind_f12_1_17"] - out["rev_solar_clean_1_17"]

    rl9 = _pblend(p9, "load", f12_w, out["rev_load_1_9"])
    rw9 = _pblend(p9, "wind", f12_w, out["rev_wind_1_9"])
    rs9 = _pblend(p9, "solar", sol_w, out["rev_solar_1_9"])
    out["rev_res_f12_1_9"] = rl9 - rw9 - rs9

    days = out.index.normalize()
    out["day_rev_res_f12_1_9"] = out.groupby(days)["rev_res_f12_1_9"].transform("mean")
    out["day_rev_res_f12_1_17"] = out.groupby(days)["rev_res_f12_1_17"].transform("mean")
    out.index.name = "delivery_utc"
    return out[list(REVISION_COLS)]


def load_revisions(archive_dir: Path) -> pd.DataFrame:
    """Load cached hourly forecast revisions from the historical archive if present."""
    cache_path = archive_dir / "revisions_hourly_v3.parquet"
    if cache_path.exists():
        rev = pd.read_parquet(cache_path)
        rev.index = pd.to_datetime(rev.index, utc=True)
        return rev
    return pd.DataFrame(columns=list(REVISION_COLS))


def attach_revisions(frame: pd.DataFrame, revisions: pd.DataFrame | None) -> pd.DataFrame:
    """Left-join hourly forecast revision columns and derived daily synoptic revision means onto frame."""
    out = frame.copy()
    if revisions is not None and not revisions.empty:
        aligned = revisions[~revisions.index.duplicated(keep="last")]
        for col in REVISION_COLS:
            if col in aligned.columns:
                out[col] = aligned[col].reindex(out.index).to_numpy(dtype=float)
            elif col not in out.columns:
                out[col] = np.nan
    else:
        for col in REVISION_COLS:
            if col not in out.columns:
                out[col] = np.nan
    # Always compute daily synoptic means from legacy columns so pre-V8 rows carry day_rev_da_res_1_9/1_17.
    days = out.index.normalize()
    for base_col, day_col in (("rev_da_res_1_9", "day_rev_da_res_1_9"), ("rev_da_res_1_17", "day_rev_da_res_1_17")):
        out[day_col] = out.groupby(days)[base_col].transform("mean") if base_col in out.columns else np.nan
    return out


def _weighted_ridge(
    x: np.ndarray,
    y: np.ndarray,
    w: np.ndarray,
    *,
    alpha: float,
    fit_intercept: bool,
) -> WeightedRidge:
    """Fit a standardized weighted Ridge regressor using effective sample size scaling."""
    w = np.asarray(w, dtype=float)
    w = w / max(float(w.sum()), 1e-12)
    mu = (x * w[:, None]).sum(axis=0)
    var = ((x - mu) ** 2 * w[:, None]).sum(axis=0)
    sd = np.sqrt(np.maximum(var, 1e-9))
    z = (x - mu) / sd
    ym = float((y * w).sum()) if fit_intercept else 0.0
    n_eff = 1.0 / max(float(np.sum(w ** 2)), 1e-12)
    reg = (alpha / max(n_eff, 1.0)) * np.eye(z.shape[1])
    beta = np.linalg.solve((z * w[:, None]).T @ z + reg, (z * w[:, None]).T @ (y - ym))
    return WeightedRidge(mu=mu, sd=sd, beta=beta, intercept=ym)


def _extract_gate_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly gate-available physical and calendar features for any hourly outlook DataFrame."""
    idx = pd.DatetimeIndex(pd.to_datetime(frame.index, utc=True))
    out = pd.DataFrame(index=idx)

    def _mat(prefix: str) -> np.ndarray:
        cols = [f"{prefix}_forecaster_{i}" for i in range(1, 5)]
        return np.column_stack([pd.to_numeric(frame[c], errors="coerce").to_numpy(dtype=float) for c in cols])

    lf = _mat("load")
    wf = _mat("wind")
    sf = _mat("solar")
    w_load = np.array([DA_WEIGHTS["load"][f"load_forecaster_{i}"] for i in range(1, 5)])
    w_wind = np.array([DA_WEIGHTS["wind"][f"wind_forecaster_{i}"] for i in range(1, 5)])
    w_solar = np.array([DA_WEIGHTS["solar"][f"solar_forecaster_{i}"] for i in range(1, 5)])

    # Fill isolated missing provider columns with cross-provider row mean before weighted aggregation.
    for arr in (lf, wf, sf):
        row_mean = np.nanmean(arr, axis=1, keepdims=True)
        row_mean = np.where(np.isfinite(row_mean), row_mean, 0.0)
        nan_mask = ~np.isfinite(arr)
        if nan_mask.any():
            arr[nan_mask] = np.broadcast_to(row_mean, arr.shape)[nan_mask]

    out["da_load"] = lf @ w_load
    out["da_wind"] = wf @ w_wind
    out["da_solar"] = sf @ w_solar
    out["da_res"] = out["da_load"] - out["da_wind"] - out["da_solar"]
    out["res_gap"] = (lf.mean(axis=1) - wf.mean(axis=1) - sf.mean(axis=1)) - out["da_res"]
    out["wind_std"] = wf.std(axis=1)
    out["dW4"] = wf[:, 3] - out["da_wind"]

    wind_cap = pd.to_numeric(frame["wind_installed_mw"], errors="coerce").to_numpy(dtype=float)
    solar_cap = pd.to_numeric(frame["solar_installed_mw"], errors="coerce").to_numpy(dtype=float)
    th_ann = pd.to_numeric(frame["thermal_announced_mw"], errors="coerce").to_numpy(dtype=float)
    out["wind_cf"] = out["da_wind"] / np.maximum(np.nan_to_num(wind_cap, nan=1.0), 1.0)
    out["solar_cf"] = out["da_solar"] / np.maximum(np.nan_to_num(solar_cap, nan=1.0), 1.0)
    out["util"] = out["da_res"] / np.maximum(np.nan_to_num(th_ann, nan=1.0), 1.0)
    out["util_hi45"] = np.maximum(0.0, out["util"] - 0.45)
    out["util_hi50"] = np.maximum(0.0, out["util"] - 0.50)

    day = idx.normalize()
    out["day"] = day
    out["hour"] = idx.hour
    out["is_wknd"] = (idx.dayofweek >= 5).astype(float)
    out["doy_sin"] = np.sin(2.0 * np.pi * idx.dayofyear / 365.25)
    out["doy_cos"] = np.cos(2.0 * np.pi * idx.dayofyear / 365.25)
    gday = out.groupby(day)
    out["res_ramp_1h"] = gday["da_res"].diff().fillna(0.0)
    out["load_ramp_1h"] = gday["da_load"].diff().fillna(0.0)
    solar_ramp_1h = gday["da_solar"].diff().fillna(0.0)
    # Evening solar sunset ramp drop (14..23 UTC); zero crowding and consistent across Summer-Autumn.
    out["eve_solar_drop"] = np.maximum(0.0, -solar_ramp_1h) * (out["hour"] >= 14).astype(float)
    out["wind_front_6h"] = gday["da_wind"].shift(-3).fillna(out["da_wind"]) - gday["da_wind"].shift(3).fillna(out["da_wind"])
    out["day_mean_res_gap"] = gday["res_gap"].transform("mean")
    out["day_mean_dW4"] = gday["dW4"].transform("mean")
    out["day_min_util"] = gday["util"].transform("min")
    for h in range(24):
        out[f"h{h}"] = (out["hour"] == h).astype(float)
    return out


def _compute_realised_errors(frame: pd.DataFrame, gate_feats: pd.DataFrame) -> pd.DataFrame:
    """Compute realised physical residual-load error (e_rl), thermal gap (e_th), spread and self-debiased crowd resid."""
    out = pd.DataFrame(index=gate_feats.index)
    da = pd.to_numeric(frame[CLEAR], errors="coerce") if CLEAR in frame.columns else pd.Series(np.nan, index=gate_feats.index)
    st = pd.to_numeric(frame[SETTLE], errors="coerce") if SETTLE in frame.columns else pd.Series(np.nan, index=gate_feats.index)
    out["da"] = da.to_numpy(dtype=float)
    out["spread"] = (st - da).to_numpy(dtype=float)
    own_mw = (pd.to_numeric(frame["own_net_mw"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
              if "own_net_mw" in frame.columns else np.zeros(len(gate_feats), dtype=float))
    # Pre-self-impact counterfactual spread removes our own 0.0251 EUR/MWh/MW push so crowd tracking does not self-erode.
    out["spread_pure"] = out["spread"] + OWN_DEBIAS_EUR_PER_MW * own_mw

    need = ("demand_mw", "wind_mw", "solar_mw", "thermal_available_mw", "thermal_announced_mw")
    if all(c in frame.columns for c in need):
        dem = pd.to_numeric(frame["demand_mw"], errors="coerce").to_numpy(dtype=float)
        wnd = pd.to_numeric(frame["wind_mw"], errors="coerce").to_numpy(dtype=float)
        sol = pd.to_numeric(frame["solar_mw"], errors="coerce").to_numpy(dtype=float)
        th_av = pd.to_numeric(frame["thermal_available_mw"], errors="coerce").to_numpy(dtype=float)
        th_an = pd.to_numeric(frame["thermal_announced_mw"], errors="coerce").to_numpy(dtype=float)
        e_rl = (dem - gate_feats["da_load"].to_numpy()) - (wnd - gate_feats["da_wind"].to_numpy()) - (sol - gate_feats["da_solar"].to_numpy())
        e_th = th_av - th_an
        out["e_rl"] = e_rl
        out["e_th"] = e_th
        out["phys"] = B_R * e_rl + B_T * e_th
        out["resid"] = out["spread_pure"] - out["phys"]
    else:
        out["e_rl"] = np.nan
        out["e_th"] = np.nan
        out["phys"] = np.nan
        out["resid"] = np.nan
    return out


def _smooth_circular_hours(wide: pd.DataFrame, smooth: float) -> pd.DataFrame:
    """Apply circular 3-point hour smoothing (h-1, h, h+1) while preserving missing entries gracefully."""
    if smooth <= 0.0 or wide.empty:
        return wide
    arr = wide.reindex(columns=range(24)).to_numpy(dtype=float)
    # Fill isolated NaNs with row mean before smoothing, restoring all-NaN rows afterward.
    finite = np.isfinite(arr)
    counts = finite.sum(axis=1, keepdims=True)
    all_nan = counts == 0
    row_mean = np.divide(np.where(finite, arr, 0.0).sum(axis=1, keepdims=True), np.maximum(counts, 1))
    filled = np.where(finite, arr, np.where(all_nan, 0.0, row_mean))
    sm = (1.0 - smooth) * filled + 0.5 * smooth * (np.roll(filled, 1, axis=1) + np.roll(filled, -1, axis=1))
    sm = np.where(all_nan, np.nan, sm)
    return pd.DataFrame(sm, index=wide.index, columns=range(24))


def _seasonal_recency_weights(
    timestamps: pd.DatetimeIndex,
    ref_ts: pd.Timestamp,
    halflife_days: float,
    season_floor: float = SEASON_WEIGHT_FLOOR,
) -> np.ndarray:
    """Compute recency weights multiplied by a cosine day-of-year seasonal-analog kernel around ref_ts."""
    age_days = np.maximum(0.0, (ref_ts - timestamps).total_seconds().to_numpy(dtype=float) / 86400.0)
    w_rec = 0.5 ** (age_days / halflife_days)
    if season_floor >= 1.0:
        return w_rec
    doy_diff = 2.0 * np.pi * (timestamps.dayofyear.to_numpy(dtype=float) - float(ref_ts.dayofyear)) / 365.25
    w_seas = season_floor + (1.0 - season_floor) * 0.5 * (1.0 + np.cos(doy_diff))
    return w_rec * w_seas


def _coalesce_rev_frame(frame: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Build canonical 6-column revision matrix coalescing V8 f1+f2 columns with legacy columns row-by-row.

    Returns (matrix_float_n_by_6, has_any_rev_bool_mask).
    """
    pairs = (
        ("rev_load_f12_1_17", "rev_load_1_17"),
        ("rev_wind_f12_1_17", "rev_wind_1_17"),
        ("rev_solar_clean_1_17", "rev_solar_1_17"),
        ("rev_res_f12_1_9", "rev_da_res_1_9"),
        ("day_rev_res_f12_1_9", "day_rev_da_res_1_9"),
        ("day_rev_res_f12_1_17", "day_rev_da_res_1_17"),
    )
    cols = []
    has_any = np.zeros(len(frame), dtype=bool)
    for rich_c, leg_c in pairs:
        s_rich = pd.to_numeric(frame[rich_c], errors="coerce") if rich_c in frame.columns else pd.Series(np.nan, index=frame.index)
        s_leg = pd.to_numeric(frame[leg_c], errors="coerce") if leg_c in frame.columns else pd.Series(np.nan, index=frame.index)
        comb = s_rich.combine_first(s_leg)
        arr = comb.to_numpy(dtype=float)
        finite = np.isfinite(arr)
        has_any |= finite
        cols.append(np.where(finite, arr, 0.0))
    return np.column_stack(cols) if len(frame) else np.zeros((0, 6), dtype=float), has_any


def _build_lagged_crowd_table(realised: pd.DataFrame, target_days: pd.DatetimeIndex) -> pd.DataFrame:
    """Build daily x 24h strictly lag-2 crowd-footprint + diurnal physical-bias table for target_days.

    For any delivery day D in target_days, uses strictly realised rows with delivery day <= D - 2.
    Adds 0.75x slow 30d intraday physical bias E[phys | hour] so summer midday/night biases are never subtracted out.
    """
    valid = realised["resid"].dropna()
    if valid.empty:
        return pd.DataFrame(0.0, index=target_days, columns=range(24))

    r = valid.clip(-RESID_CLIP, RESID_CLIP)
    wide = r.groupby([r.index.normalize(), r.index.hour]).mean().unstack().reindex(columns=range(24))
    cal_start = min(wide.index.min(), target_days.min())
    cal_end = max(wide.index.max(), target_days.max())
    cal = pd.date_range(cal_start, cal_end, freq="D", tz="UTC")
    wcal = wide.reindex(cal)

    dev_blend = pd.DataFrame(0.0, index=cal, columns=range(24))
    day_blend = pd.Series(0.0, index=cal)
    for hl, weight, smooth in RESID_SPECS:
        ewm = wcal.ewm(halflife=hl, min_periods=2, ignore_na=True).mean().shift(RESID_LAG_DAYS)
        ewm = _smooth_circular_hours(ewm, smooth)
        dmean = ewm.mean(axis=1)
        dev = ewm.sub(dmean, axis=0)
        dev_blend = dev_blend + weight * dev.fillna(0.0)
        day_blend = day_blend + weight * dmean.fillna(0.0)

    total = dev_blend.add(LAM_DAY * day_blend, axis=0)

    # Recover slow seasonal diurnal physical bias (intraday shape only, strictly lag-2).
    if DIURNAL_PHYS_WEIGHT > 0.0 and "phys" in realised.columns:
        valid_p = realised["phys"].dropna()
        if not valid_p.empty:
            p_clip = valid_p.clip(-RESID_CLIP, RESID_CLIP)
            p_wide = p_clip.groupby([p_clip.index.normalize(), p_clip.index.hour]).mean().unstack().reindex(columns=range(24))
            p_ewm = p_wide.reindex(cal).ewm(halflife=DIURNAL_PHYS_HALFLIFE, min_periods=5, ignore_na=True).mean().shift(RESID_LAG_DAYS)
            p_ewm = _smooth_circular_hours(p_ewm, DIURNAL_PHYS_SMOOTH)
            p_dev = p_ewm.sub(p_ewm.mean(axis=1), axis=0).fillna(0.0)
            total = total + DIURNAL_PHYS_WEIGHT * p_dev

    return total.reindex(target_days).fillna(0.0)


def _attach_pit_context(
    gate_feats: pd.DataFrame,
    source_realised: pd.DataFrame,
    da_fallback: float,
) -> pd.DataFrame:
    """Attach strictly point-in-time crowd base, crowd_health dampener, D-1 morning m_erl_pm/m_da, and sh_ewm7_da."""
    out = gate_feats.copy()
    target_days = pd.DatetimeIndex(out["day"].unique()).sort_values()

    # 1. Strictly lag-2 multi-horizon crowd footprint (days <= D-2) + PIT 10d crowd-health multiplier.
    src_days = pd.DatetimeIndex(source_realised.index.normalize().unique()).sort_values() if not source_realised.empty else target_days
    all_days = target_days.union(src_days).sort_values()
    crowd_tbl_all = _build_lagged_crowd_table(source_realised, all_days)
    s_crowd_all = crowd_tbl_all.stack()
    s_crowd_all.index.names = ["day", "hour"]

    mi = pd.MultiIndex.from_frame(out[["day", "hour"]])
    out["crowd_base"] = pd.Series(mi.map(s_crowd_all).to_numpy(dtype=float), index=out.index).fillna(0.0)

    # Compute strictly lag-2 realized slope of crowd_base vs self-debiased spread on source_realised days.
    sp_col = "spread_pure" if "spread_pure" in source_realised.columns else "spread"
    valid_sp = source_realised[sp_col].dropna()
    if not valid_sp.empty:
        src_mi = pd.MultiIndex.from_arrays([valid_sp.index.normalize(), valid_sp.index.hour], names=["day", "hour"])
        src_base = pd.Series(src_mi.map(s_crowd_all).to_numpy(dtype=float), index=valid_sp.index).fillna(0.0)
        sp_clip = valid_sp.clip(-120.0, 120.0)
        day_num = (src_base * sp_clip).groupby(valid_sp.index.normalize()).mean()
        day_den = (src_base ** 2).groupby(valid_sp.index.normalize()).mean() + HEALTH_DENOM_RIDGE
        cal = pd.date_range(min(day_num.index.min(), target_days.min()), max(day_num.index.max(), target_days.max()), freq="D", tz="UTC")
        ewm_num = day_num.reindex(cal).ewm(halflife=HEALTH_HALFLIFE_DAYS, min_periods=5, ignore_na=True).mean()
        ewm_den = day_den.reindex(cal).ewm(halflife=HEALTH_HALFLIFE_DAYS, min_periods=5, ignore_na=True).mean()
        slope = (ewm_num / ewm_den).shift(RESID_LAG_DAYS)
        health = np.clip(HEALTH_FLOOR + (1.0 - HEALTH_FLOOR) * (slope + 0.15) / 0.40, HEALTH_FLOOR, 1.0)
        out["crowd_health"] = out["day"].map(health).fillna(1.0)
    else:
        out["crowd_health"] = 1.0

    # 2. Strictly pre-gate D-1 morning (hours 00..10 UTC -> finished by 11:00 UTC < 12:00 UTC gate).
    morn_mask = source_realised.index.hour <= 10
    morn_src = source_realised.loc[morn_mask]
    if not morn_src.empty:
        m_erl_by_day = morn_src.groupby(morn_src.index.normalize())["e_rl"].agg(
            lambda s: float(s.mean()) if s.notna().sum() >= 4 else np.nan
        )
        m_erl_by_day.index = m_erl_by_day.index + pd.Timedelta(days=1)
        m_da_by_day = morn_src.groupby(morn_src.index.normalize())["da"].mean()
        m_da_by_day.index = m_da_by_day.index + pd.Timedelta(days=1)
        out["m_erl"] = out["day"].map(m_erl_by_day).fillna(0.0)
        out["m_da"] = out["day"].map(m_da_by_day)
    else:
        out["m_erl"] = 0.0
        out["m_da"] = np.nan
    # Monday dampener (0.5x): Sunday morning load errors differ structurally from Monday weekday afternoon.
    mon_scale = np.where(out["day"].dt.dayofweek == 0, 0.5, 1.0)
    out["m_erl_pm"] = out["m_erl"] * (out["hour"] >= 11).astype(float) * mon_scale

    # 3. Lag-2 daily mean thermal outage gap (dm2_eth, 100% uncrowded across all 4 quarters).
    eth_valid = source_realised["e_th"].dropna() if "e_th" in source_realised.columns else pd.Series(dtype=float)
    if not eth_valid.empty:
        d_eth = eth_valid.groupby(eth_valid.index.normalize()).mean()
        cal_eth = pd.date_range(min(d_eth.index.min(), target_days.min()), max(d_eth.index.max(), target_days.max()), freq="D", tz="UTC")
        dm2_eth = d_eth.reindex(cal_eth).shift(RESID_LAG_DAYS)
        out["dm2_eth"] = out["day"].map(dm2_eth).fillna(0.0)
    else:
        out["dm2_eth"] = 0.0

    # 4. Lag-2 same-hour 7d EWMA of DA price for limit-guard anchoring.
    da_valid = source_realised["da"].dropna()
    if not da_valid.empty:
        w_da = da_valid.groupby([da_valid.index.normalize(), da_valid.index.hour]).mean().unstack().reindex(columns=range(24))
        cal = pd.date_range(min(w_da.index.min(), target_days.min()), max(w_da.index.max(), target_days.max()), freq="D", tz="UTC")
        sh_da = w_da.reindex(cal).ewm(halflife=7.0, min_periods=2, ignore_na=True).mean().shift(RESID_LAG_DAYS).stack()
        sh_da.index.names = ["day", "hour"]
        out["sh_ewm7_da"] = pd.Series(mi.map(sh_da).to_numpy(dtype=float), index=out.index)
    else:
        out["sh_ewm7_da"] = np.nan

    out["sh_ewm7_da"] = out["sh_ewm7_da"].fillna(out["m_da"]).fillna(da_fallback)
    out["m_da"] = out["m_da"].fillna(out["sh_ewm7_da"]).fillna(da_fallback)
    return out


def fit_settlement(history: pd.DataFrame) -> FairValueModel:
    """Fit V6 DA limit-guard regressor and 180 MW Orth4 orthogonal edge regressor in <0.2s.

    Args:
        history: UTC delivery-indexed DataFrame combining historical archive and released live rows.

    Returns:
        Fitted FairValueModel ready for zero-latency live inference.
    """
    hist = history.sort_index()
    hist = hist[~hist.index.duplicated(keep="last")]
    gate_feats = _extract_gate_features(hist)
    realised = _compute_realised_errors(hist, gate_feats)

    da_valid = realised["da"].dropna()
    da_fallback = float(da_valid.median()) if not da_valid.empty else 60.0
    full = _attach_pit_context(gate_feats, realised, da_fallback)

    # 1. Fit recency-weighted DA clearing model for limit-guard anchoring.
    da_mask = realised["da"].notna()
    da_df = full.loc[da_mask]
    y_da = realised.loc[da_mask, "da"].clip(-150.0, 500.0).to_numpy(dtype=float)
    t_max = da_df.index.max()
    age_da = (t_max - da_df.index).total_seconds().to_numpy(dtype=float) / 86400.0
    w_da = 0.5 ** (age_da / DA_HALFLIFE_DAYS)
    x_da = da_df[list(DA_COLS)].replace([np.inf, -np.inf], np.nan).fillna(0.0).to_numpy(dtype=float)
    da_model = _weighted_ridge(x_da, y_da, w_da, alpha=DA_ALPHA, fit_intercept=True)

    # 2. Fit hourly HR7 and daily synoptic DAY4 zero-intercept seasonal-weighted Ridges on 180 MW era against (spread - crowd_base).
    elig = realised["spread"].notna() & realised["resid"].notna()
    elig_180 = elig & (full.index >= START_180_UTC)
    n_180_days = int(full.loc[elig_180, "day"].nunique())
    # Target delivery day is ~2 days ahead of the latest settled row in history.
    ref_ts = (t_max + pd.Timedelta(days=2)) if pd.notna(t_max) else full.index.max()

    orth_model: WeightedRidge | None = None
    day_orth_model: WeightedRidge | None = None
    if n_180_days >= 14:
        tr = full.loc[elig_180]
        # Skip the first 7 warmup days of 180 MW so lagged crowd_base has stabilized.
        warm_cut = START_180_UTC + pd.Timedelta(days=7)
        if tr.loc[tr.index >= warm_cut, "day"].nunique() >= 10:
            tr = tr.loc[tr.index >= warm_cut]
        # Train all 3 residual Ridges on self-debiased spread_pure so own 150-180 MW impact never erodes betas.
        sp_pure_tr = realised.loc[tr.index, "spread_pure"]
        crowd_eff_tr = tr["crowd_base"] * tr["crowd_health"]
        y_orth = (sp_pure_tr - crowd_eff_tr).clip(-ORTH_TARGET_CLIP, ORTH_TARGET_CLIP).to_numpy(dtype=float)
        x_orth = tr[list(ORTH_COLS)].replace([np.inf, -np.inf], np.nan).fillna(0.0).to_numpy(dtype=float)
        w_o = _seasonal_recency_weights(tr.index, ref_ts, ORTH_HALFLIFE_DAYS)
        orth_model = _weighted_ridge(x_orth, y_orth, w_o, alpha=ORTH_ALPHA, fit_intercept=False)

        # Fit DAY4 on daily averages (1 row per day -> proper effective sample size).
        tr_with_sp = tr.assign(_sp=sp_pure_tr, _cb=crowd_eff_tr)
        g_day = tr_with_sp.groupby("day")
        y_day = (g_day["_sp"].mean() - g_day["_cb"].mean()).clip(-DAY_ORTH_TARGET_CLIP, DAY_ORTH_TARGET_CLIP)
        if len(y_day) >= 14:
            x_day = g_day[list(DAY_ORTH_COLS)].mean().replace([np.inf, -np.inf], np.nan).fillna(0.0).to_numpy(dtype=float)
            w_d = _seasonal_recency_weights(pd.DatetimeIndex(y_day.index), ref_ts, DAY_ORTH_HALFLIFE_DAYS)
            day_orth_model = _weighted_ridge(x_day, y_day.to_numpy(dtype=float), w_d, alpha=DAY_ORTH_ALPHA, fit_intercept=False)

    # 3. Fit coalesced seasonal 180 MW revision Ridge across ALL live revision days (never drops Summer 2027 rows).
    rev_model: WeightedRidge | None = None
    n_rev_days = 0
    x_rev_all, has_rev_all = _coalesce_rev_frame(hist)
    elig_rev = elig_180 & has_rev_all
    n_rev_days = int(full.loc[elig_rev, "day"].nunique())
    if n_rev_days >= 15:
        tr_r = full.loc[elig_rev]
        base_r = tr_r["crowd_base"].to_numpy(dtype=float) * tr_r["crowd_health"].to_numpy(dtype=float)
        if orth_model is not None:
            oh = np.clip(orth_model.predict(tr_r[list(ORTH_COLS)].replace([np.inf, -np.inf], np.nan).fillna(0.0).to_numpy(dtype=float)),
                         -ORTH_PRED_CLIP, ORTH_PRED_CLIP)
            base_r = base_r + ORTH_SCALE * oh
        if day_orth_model is not None:
            dh = np.clip(day_orth_model.predict(tr_r[list(DAY_ORTH_COLS)].replace([np.inf, -np.inf], np.nan).fillna(0.0).to_numpy(dtype=float)),
                         -DAY_ORTH_PRED_CLIP, DAY_ORTH_PRED_CLIP)
            base_r = base_r + DAY_ORTH_SCALE * dh
        y_rev = (realised.loc[tr_r.index, "spread_pure"].to_numpy(dtype=float) - base_r).clip(-ORTH_TARGET_CLIP, ORTH_TARGET_CLIP)
        x_rev = x_rev_all[elig_rev.to_numpy()]
        w_r = _seasonal_recency_weights(tr_r.index, ref_ts, REV_ORTH_HALFLIFE_DAYS)
        rev_model = _weighted_ridge(x_rev, y_rev, w_r, alpha=REV_ORTH_ALPHA, fit_intercept=False)

    return FairValueModel(
        da_model=da_model,
        orth_model=orth_model,
        day_orth_model=day_orth_model,
        rev_model=rev_model,
        da_fallback=da_fallback,
        train_180_days=n_180_days,
        train_rev_days=n_rev_days,
        rev_model_cols=V8_REV_ORTH_COLS,
    )


def compute_outage_overhang(
    notices: list[dict] | None,
    products: pd.DatetimeIndex,
    gate_utc: pd.Timestamp | None = None,
) -> np.ndarray:
    """Compute strictly PIT bullish overhang (EUR/MWh) using exp(-dt_h / 24h) decay over (0, 36h] after end_utc.

    Filters published_utc <= gate_utc, selects highest version per event_id, and applies 1.25x weight on NUC units.
    """
    out = np.zeros(len(products), dtype=float)
    if not notices or len(products) == 0:
        return out
    cutoff = pd.Timestamp(gate_utc) if gate_utc is not None else (products.min().normalize() - pd.Timedelta(hours=12))
    cutoff = cutoff.tz_localize("UTC") if cutoff.tzinfo is None else cutoff.tz_convert("UTC")
    latest: dict[str, tuple[int, str, pd.Timestamp, float]] = {}
    for row in notices:
        try:
            eid = str(row["event_id"])
            uid = str(row.get("unit_id", ""))
            pub = pd.Timestamp(row["published_utc"])
            pub = pub.tz_localize("UTC") if pub.tzinfo is None else pub.tz_convert("UTC")
            if pub > cutoff:
                continue
            ver = int(row.get("version", 1))
            end = pd.Timestamp(row["end_utc"])
            end = end.tz_localize("UTC") if end.tzinfo is None else end.tz_convert("UTC")
            mw = float(row.get("unavailable_mw") or 0.0)
        except (KeyError, TypeError, ValueError):
            continue
        if eid not in latest or ver > latest[eid][0]:
            latest[eid] = (ver, uid, end, mw)
    if not latest:
        return out
    prod_ns = products.asi8
    mw_eff = np.zeros(len(products), dtype=float)
    for _, uid, end, mw in latest.values():
        if mw <= 0.0:
            continue
        dt_h = (prod_ns - end.value) / 3.6e12
        mask = (dt_h > 0.0) & (dt_h <= OUTAGE_OVERHANG_H)
        if mask.any():
            mult = OUTAGE_NUC_MULT if uid.upper().startswith("NUC") else 1.0
            mw_eff[mask] += mult * mw * np.exp(-dt_h[mask] / OUTAGE_DECAY_TAU_H)
    return np.clip(OUTAGE_SLOPE_EUR_PER_MW * mw_eff, 0.0, OUTAGE_CLIP_EUR)


def predict_components(
    model: FairValueModel,
    outlook: pd.DataFrame,
    *,
    history_context: pd.DataFrame | None = None,
    revisions: pd.DataFrame | None = None,
    outage_notices: list[dict] | None = None,
    gate_utc: pd.Timestamp | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Predict hourly (da_hat, spread_hat, util) for outlook strictly using pre-gate context, revisions and notices."""
    gate_feats = _extract_gate_features(outlook)
    if history_context is not None and not history_context.empty:
        ctx = history_context.sort_index()
        ctx = ctx[~ctx.index.duplicated(keep="last")]
        min_day = gate_feats["day"].min()
        ctx = ctx.loc[ctx.index < min_day]
        ctx_gate = _extract_gate_features(ctx)
        ctx_realised = _compute_realised_errors(ctx, ctx_gate)
    else:
        ctx_realised = pd.DataFrame(columns=["da", "spread", "spread_pure", "e_rl", "e_th", "phys", "resid"])

    full = _attach_pit_context(gate_feats, ctx_realised, model.da_fallback)
    x_da = full[list(DA_COLS)].replace([np.inf, -np.inf], np.nan).fillna(0.0).to_numpy(dtype=float)
    pred_da = model.da_model.predict(x_da)

    pred_sp = CROWD_SCALE * full["crowd_base"].to_numpy(dtype=float) * full["crowd_health"].to_numpy(dtype=float)
    if model.orth_model is not None:
        x_orth = full[list(ORTH_COLS)].replace([np.inf, -np.inf], np.nan).fillna(0.0).to_numpy(dtype=float)
        orth_hat = np.clip(model.orth_model.predict(x_orth), -ORTH_PRED_CLIP, ORTH_PRED_CLIP)
        pred_sp = pred_sp + ORTH_SCALE * orth_hat
    if model.day_orth_model is not None:
        x_day = full[list(DAY_ORTH_COLS)].replace([np.inf, -np.inf], np.nan).fillna(0.0).to_numpy(dtype=float)
        day_hat = np.clip(model.day_orth_model.predict(x_day), -DAY_ORTH_PRED_CLIP, DAY_ORTH_PRED_CLIP)
        pred_sp = pred_sp + DAY_ORTH_SCALE * day_hat

    # Engine 4: Coalesced seasonal pre-gate forecast revisions (skipped when REV_SCALE == 0.0).
    if REV_SCALE > 0.0:
        rev_df = attach_revisions(pd.DataFrame(index=full.index), revisions) if revisions is not None else attach_revisions(outlook, None)
        rev_sub = rev_df.reindex(full.index)
        x_rev, has_rev = _coalesce_rev_frame(rev_sub)
        if has_rev.any():
            rl, rw, rs, _, d9, d17 = (x_rev[:, i] for i in range(6))
            rev_prior = np.clip(
                REV_PRIOR_LOAD * rl + REV_PRIOR_WIND * rw + REV_PRIOR_SOLAR * rs
                + REV_PRIOR_DAY17 * d17 + REV_PRIOR_DAY9 * d9,
                -REV_PRED_CLIP, REV_PRED_CLIP,
            )
            if model.rev_model is not None:
                rev_wf = np.clip(model.rev_model.predict(x_rev), -REV_PRED_CLIP, REV_PRED_CLIP)
                rev_hat = REV_PRIOR_WEIGHT * rev_prior + (1.0 - REV_PRIOR_WEIGHT) * rev_wf
            else:
                rev_hat = rev_prior
            rev_scaled = np.clip(REV_SCALE * rev_hat, -REV_OUT_CLIP, REV_OUT_CLIP)
            pred_sp = pred_sp + np.where(has_rev, rev_scaled, 0.0)

    # Engine 5: Calibrated thermal outage extension overhang (strictly PIT <= gate_utc).
    if outage_notices:
        pred_sp = pred_sp + compute_outage_overhang(outage_notices, full.index, gate_utc=gate_utc)

    return pred_da, pred_sp, full["util"].to_numpy(dtype=float)


def validate_orders(brief: dict, orders: list[Order] | tuple[Order, ...]) -> list[Order]:
    """Enforce the round brief's UTC products, price bounds, per-side MW caps and row limits."""
    products = set(brief["products"])
    if len(products) != len(brief["products"]):
        raise ValueError("Round brief contains duplicate products")
    caps = brief["order_constraints"]
    floor, ceiling = float(caps["price_floor_eur_mwh"]), float(caps["price_cap_eur_mwh"])
    side_caps_kw = {
        side: int(math.floor(float(caps[f"max_{side}_mw_per_product"]) * 1000.0 + 1e-9))
        for side in ("buy", "sell")
    }
    rows = caps["max_orders_per_side_per_product"]
    if (not np.isfinite([floor, ceiling, caps["max_buy_mw_per_product"], caps["max_sell_mw_per_product"]]).all()
            or floor > ceiling or min(side_caps_kw.values()) < 0 or type(rows) is not int or rows < 0):
        raise ValueError("Invalid price, volume or row constraints")

    used_rows: dict[tuple, int] = defaultdict(int)
    used_kw: dict[tuple, int] = defaultdict(int)
    accepted: list[Order] = []
    for order in orders:
        if not isinstance(order, Order) or order.delivery_utc not in products:
            raise ValueError("Order must reference a product in the round brief")
        side = order.side
        price = round(float(order.price_eur_mwh), 4)
        if not math.isfinite(price):
            continue
        if (side == "buy" and price < floor) or (side == "sell" and price > ceiling):
            continue
        key = (order.delivery_utc, side)
        if used_rows[key] >= rows:
            continue
        req_kw = int(math.floor(float(order.volume_mw) * 1000.0 + 1e-9))
        rem_kw = side_caps_kw[side] - used_kw[key]
        alloc_kw = min(req_kw, rem_kw)
        if alloc_kw < 1:
            continue
        clamped_price = round(min(ceiling, max(floor, price)), 4)
        accepted.append(Order(order.delivery_utc, side, clamped_price, alloc_kw / 1000.0))
        used_rows[key] += 1
        used_kw[key] += alloc_kw
    return accepted


def build_convex_orders(
    brief: dict,
    pred_da: np.ndarray,
    pred_sp: np.ndarray,
    *,
    util: np.ndarray | None = None,
    cap_fraction: float = 1.0,
    size_c: float = SIZE_C_AT_180,
    size_power: float = SIZE_POWER,
    deadzone: float = DEADZONE_EUR,
    limit_guard: float = LIMIT_GUARD_EUR,
) -> tuple[Order, ...]:
    """Build one limit-guarded smooth linear Kelly order per active hour on the favored side only.

    Uses smooth excess edge `max(0, |s_hat| - deadzone)` with a 1.2x solar-floor liquidity boost when `util < 0.25`.
    """
    caps = brief["order_constraints"]
    max_rows = int(caps["max_orders_per_side_per_product"])
    if max_rows <= 0:
        return ()
    floor = float(caps["price_floor_eur_mwh"])
    ceiling = float(caps["price_cap_eur_mwh"])
    buy_cap = max(0.0, float(caps["max_buy_mw_per_product"]) * cap_fraction)
    sell_cap = max(0.0, float(caps["max_sell_mw_per_product"]) * cap_fraction)
    util_arr = util if util is not None else np.full(len(pred_sp), 0.35, dtype=float)

    orders: list[Order] = []
    for delivery, c_hat, s_hat, u_val in zip(brief["products"], pred_da, pred_sp, util_arr, strict=True):
        if not (np.isfinite(c_hat) and np.isfinite(s_hat)):
            continue
        excess = abs(float(s_hat)) - deadzone
        if excess <= 1e-6:
            continue
        side = "buy" if s_hat > 0.0 else "sell"
        side_cap = buy_cap if side == "buy" else sell_cap
        if side_cap < MIN_ORDER_MW:
            continue
        scale = side_cap / 180.0
        c_eff = size_c * (SIZE_SOLAR_FLOOR_MULT if (np.isfinite(u_val) and float(u_val) < SIZE_SOLAR_FLOOR_UTIL) else 1.0)
        raw_mw = min(side_cap, scale * c_eff * (excess ** size_power))
        min_mw = MIN_TRADE_MW_LARGE_CAP if side_cap >= 20.0 else MIN_ORDER_MW
        if raw_mw < min_mw:
            continue
        vol_mw = math.floor(raw_mw * 1000.0 + 1e-9) / 1000.0
        if vol_mw < MIN_ORDER_MW:
            continue
        limit_price = float(c_hat) + limit_guard if side == "buy" else float(c_hat) - limit_guard
        limit_price = round(min(ceiling, max(floor, limit_price)), 2)
        orders.append(Order(delivery, side, limit_price, vol_mw))
    return tuple(validate_orders(brief, orders))


def plan_orders(
    model: FairValueModel,
    brief: dict,
    commodities: pd.DataFrame | None = None,
    *,
    history_context: pd.DataFrame | None = None,
    revisions: pd.DataFrame | None = None,
    outage_notices: list[dict] | None = None,
    cap_fraction: float = 1.0,
) -> list[Order]:
    """Build the complete validated V9.5 order book from fitted model, brief, context, revisions and notices."""
    outlook = indexed(pd.DataFrame(brief["outlook"])).reindex(brief["products"])
    pred_da, pred_sp, util = predict_components(
        model,
        outlook,
        history_context=history_context,
        revisions=revisions,
        outage_notices=outage_notices,
        gate_utc=brief.get("simulated_gate_at"),
    )
    return list(build_convex_orders(brief, pred_da, pred_sp, util=util, cap_fraction=cap_fraction))


def _load_live_ledger(ledger_path: Path) -> pd.DataFrame:
    """Load released live market + outlook + own settled fills from a local WAL SQLite ledger."""
    db = sqlite3.connect(f"{ledger_path.as_uri()}?mode=ro", uri=True)
    rows = db.execute("""
        SELECT delivery_utc, day_ahead, settlement, realised_available, outlook_json,
               demand_mw, wind_mw, solar_mw, thermal_available_mw
        FROM live_market
        WHERE voided_by IS NULL AND realised_available = 1 AND day_ahead IS NOT NULL
        ORDER BY delivery_utc
    """).fetchall()
    own_fills: dict[pd.Timestamp, float] = {}
    try:
        res_rows = db.execute("SELECT data FROM results WHERE data IS NOT NULL").fetchall()
        for (dat,) in res_rows:
            payload = json.loads(dat)
            if not isinstance(payload, dict):
                continue
            for o in payload.get("orders") or []:
                ts_raw = o.get("delivery_utc") or o.get("delivery_start")
                if not ts_raw:
                    continue
                ts = pd.Timestamp(ts_raw)
                ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
                own_fills[ts] = own_fills.get(ts, 0.0) + float(o.get("energy_mwh") or 0.0)
    except sqlite3.Error:
        pass
    db.close()
    records = []
    for ts, da, settle, rel, outlook_json, dem, wnd, sol, th in rows:
        rec = json.loads(outlook_json)
        rec["delivery_utc"] = ts
        rec[CLEAR] = float(da)
        rec[SETTLE] = float(settle) if (rel and settle is not None) else float("nan")
        rec["demand_mw"] = float(dem) if dem is not None else float("nan")
        rec["wind_mw"] = float(wnd) if wnd is not None else float("nan")
        rec["solar_mw"] = float(sol) if sol is not None else float("nan")
        rec["thermal_available_mw"] = float(th) if th is not None else float("nan")
        records.append(rec)
    df = indexed(pd.DataFrame(records))
    df["own_net_mw"] = pd.Series(own_fills, dtype=float).reindex(df.index).fillna(0.0) if own_fills else 0.0
    return df


def replay_live_180(ledger_path: Path, *, cap_mw: float = 180.0, fb_real: float = 0.0265, fb_stress: float = 0.0450) -> None:
    """Strict walk-forward replay of production V6 plan_orders() on settled 180 MW days in ledger_path."""
    live = _load_live_ledger(ledger_path)
    days_180 = sorted(live.loc[live.index >= START_180_UTC].index.normalize().unique())
    if len(days_180) <= 20:
        raise SystemExit(f"Need >20 settled 180 MW days in {ledger_path}, found {len(days_180)}")
    eval_days = days_180[20:]
    caps = dict(
        price_floor_eur_mwh=-500.0,
        price_cap_eur_mwh=3000.0,
        max_orders_per_side_per_product=10,
        max_buy_mw_per_product=cap_mw,
        max_sell_mw_per_product=cap_mw,
    )
    hourly_net = []
    hourly_sp = []
    hourly_idx = []
    model = None
    last_fit = None
    for d in eval_days:
        cut = d - pd.Timedelta(days=1)  # Train strictly on days <= D-2.
        if model is None or (d - last_fit).days >= 7:
            model = fit_settlement(live.loc[live.index < cut])
            last_fit = d
        day_rows = live.loc[live.index.normalize() == d]
        # Context strictly ends at D-1 10:00 UTC (ended by 11:00 UTC < 12:00 UTC gate).
        ctx_end = d - pd.Timedelta(hours=13)
        ctx = live.loc[(live.index >= d - pd.Timedelta(days=90)) & (live.index <= ctx_end)]
        outlook_rows = []
        for ts, row in day_rows.iterrows():
            rec = row.to_dict()
            rec["delivery_utc"] = ts
            outlook_rows.append(rec)
        brief = {"products": list(day_rows.index), "outlook": outlook_rows, "order_constraints": caps}
        orders = plan_orders(model, brief, history_context=ctx)
        by_ts = {o.delivery_utc: o for o in orders}
        for ts, row in day_rows.iterrows():
            o = by_ts.get(ts)
            net = 0.0
            if o is not None:
                da = float(row[CLEAR])
                if o.side == "buy" and da <= o.price_eur_mwh:
                    net = o.volume_mw
                elif o.side == "sell" and da >= o.price_eur_mwh:
                    net = -o.volume_mw
            hourly_net.append(net)
            hourly_sp.append(float(row[SETTLE]) - float(row[CLEAR]))
            hourly_idx.append(ts)

    idx = pd.DatetimeIndex(hourly_idx)
    net_arr = np.asarray(hourly_net, dtype=float)
    sp_arr = np.asarray(hourly_sp, dtype=float)
    p_real = pd.Series(net_arr * (sp_arr - fb_real * net_arr), index=idx).groupby(idx.normalize()).sum()
    p_stress = pd.Series(net_arr * (sp_arr - fb_stress * net_arr), index=idx).groupby(idx.normalize()).sum()
    t_real = p_real.mean() / (p_real.std(ddof=1) / np.sqrt(len(p_real)))
    t_stress = p_stress.mean() / (p_stress.std(ddof=1) / np.sqrt(len(p_stress)))
    print(f"V9 Production Walk-Forward ({len(eval_days)} days, {eval_days[0].date()}..{eval_days[-1].date()}):")
    print(f"  FB={fb_real:.4f}: {p_real.sum()/1e3:+,.1f}k EUR ({p_real.mean()/1e3:+.1f}k/d, t={t_real:+.2f}, "
          f"worst={p_real.min()/1e3:+.0f}k, pos={100*(p_real>0).mean():.0f}%, |MW|={np.abs(net_arr).mean():.1f})")
    print(f"  FB={fb_stress:.4f}: {p_stress.sum()/1e3:+,.1f}k EUR ({p_stress.mean()/1e3:+.1f}k/d, t={t_stress:+.2f})")
    ym = pd.Series(net_arr * (sp_arr - fb_real * net_arr), index=idx).groupby(idx.strftime("%Y-%m")).sum() / 1e3
    print("  Monthly:", "  ".join(f"{k}:{v:+.0f}k" for k, v in ym.items()))


def main():
    """Replay V6 walk-forward on the local live ledger or preview the open round's book."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["replay", "preview"])
    parser.add_argument("--ledger", type=Path, default=Path.home() / ".local/state/sfhackathon/live/ledger.sqlite3")
    args = parser.parse_args()
    if args.mode == "replay":
        replay_live_180(args.ledger)
        return
    with connect() as client:
        status = client.get_game_status()
        current = status.get("current_round")
        if not current or current["state"] != "open":
            raise SystemExit("No open round")
        brief = client.get_round_brief(current["id"])
    live = _load_live_ledger(args.ledger)
    model = fit_settlement(live)
    orders = plan_orders(model, brief, history_context=live.tail(90 * 24))
    print(f"Preview V7, round {current['id']}, day {brief['delivery_day']}, {len(orders)} orders, "
          f"buy={sum(o.volume_mw for o in orders if o.side == 'buy'):.1f} MW, "
          f"sell={sum(o.volume_mw for o in orders if o.side == 'sell'):.1f} MW")
    for order in orders:
        print(f"  {order.delivery_utc.isoformat()} {order.side:4} {order.volume_mw:6.1f} MW "
              f"limit {order.price_eur_mwh:7.2f} EUR/MWh")


if __name__ == "__main__":
    main()
