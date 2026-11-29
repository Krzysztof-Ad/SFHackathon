"""V7 El Primo Mega Turbo Switcher — Phase 4 (04:00 CET, 180 MW + 3x rival crowding) strategy (branch 'tomek').

Built specifically for the 04:00 CET Phase 4 cap tripling (60 MW -> 180 MW, 10 rows/side, 20s rounds)
where both our own self-impact (~4.87 EUR/MWh at 180 MW) and collective rival crowding triple:
1. Lean Ridge+HGB DA clearing model (immune to rival-drift overfitting).
2. V7 Recency-Physical Spread Engine (120-day exponential half-life):
   - 50% Decomposed physical forecast-error sub-models (load/wind 80R/20H, solar/th_gap 50/50
     with regularized HGB) -> learned linear balancing law.
   - 50% Enhanced direct ensemble (40% Ridge + 30% Huber + 30% regHGB) with zero-API daily
     context, scarcity/curtailment kinks, weather-scarcity interactions, and thermal jumps.
3. El Primo 180 MW Crowding-Aware Execution:
   - Crowding shield on weak/flat hours (|S_hat| < 5) and V3/V7 disagreement hours at 180 MW:
     wider margin (5.8-7.0), steeper curve-slope shading (1.65x), back-loaded weights [0.55..1.65],
     and 65-70% cap trim to slash quadratic self-impact bleed.
   - El Primo Mega Turbo on Same-Sign Trend, High Conviction (|S_hat| >= 13), and Triple Agreement
     (V7 + V3 + pre-gate trend): full 180 MW aligned deployment, tight 1.35-2.0 margin, boosted beta
     (0.58-0.61), ±65 EUR/MWh reach, and 50% cap / 9-10 EUR/MWh opposite-side pullback.
4. Crowding-Stressed OOF Meta-Turbo Switcher (Safe V3 <-> V7 El Primo):
   - Internal time-ordered OOF logistic meta-model trained at 180 MW under 1.5x crowding feedback
     (0.02765 EUR/MWh/MW), blending El Primo and Safe V3 continuously with w_agg in [0.55, 1.00].
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
import math
from pathlib import Path
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import HuberRegressor, LogisticRegression, Ridge
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from sfhackathon import connect
from sfhackathon.pudzian_bazooka import (
    PudzianBazookaModel,
    build_pudzian_orders,
    fit_pudzian_bazooka,
    predict_pudzian_edge,
)
from sf_hackathon_client import Order, download_history

CLEAR = "day_ahead_price_eur_mwh"
SETTLE = "realised_price_eur_mwh"
CACHE = Path("/home/tpodl/hackathon/history")
COMMODITIES = ("gas", "coal", "co2")

# V7 El Primo Mega Turbo Switcher parameters (Phase 4 180 MW + 3x rival crowding calibrated)
RECENCY_HALF_LIFE_DAYS = 120.0
BETA_EFF = 0.50
BETA_BOOST = 0.08
TRIPLE_AGREE_BETA_BOOST = 0.03
MARGIN = 4.5  # Base margin for <= 60 MW phases
MARGIN_180_CROWD = 5.8  # Crowding-shielded base margin at 180 MW
FLAT_THRESH = 5.0
FLAT_CAP_FRAC_180 = 0.70  # Trim flat-hour 180 MW cap to slash quadratic self-impact (-51% bleed)
DISAGREE_V3_THRESH = 4.0
DISAGREE_MARGIN = 7.0
DISAGREE_CAP_FRAC_180 = 0.65
K_SCALE_180 = 1.65  # Steeper curve-slope shading at 180 MW cliffs
REACH_CAP = 65.0
IMPACT_BETA = 0.50
CROWDING_OOF_FB = 0.02765  # 1.5x virtual balancing feedback for 180 MW crowding-aware meta-switcher
SPREAD_CLIP = 120.0
MAX_LADDER_RUNGS = 10
MIN_ORDER_MW = 0.001  # 1 kW API volume resolution.
NATIVE_V3_OFFSETS = 4.5 + 30.5 * np.linspace(0.0, 1.0, MAX_LADDER_RUNGS) ** 1.35

# El Primo selective mega-turbo triggers
TREND_THRESH = 8.0
TREND_SP_MIN = 4.0
TREND_MARGIN = 1.6
TRIPLE_TREND_MARGIN = 1.35
TREND_OPP_MARGIN = 10.0
TREND_K_SCALE = 0.70

CONV_THRESH = 13.0
CONV_MARGIN = 2.0
CONV_OPP_MARGIN = 9.0
CONV_K_SCALE = 0.75
OPP_CAP_FRAC = 0.50  # Cut counter-trend side to 50% MW during high-conviction / trend runs

# Crowding-aware Meta-Turbo switcher floor/ceiling
META_MIN_WEIGHT = 0.55
META_MAX_WEIGHT = 1.00
DEFAULT_MODE = "pudzian_bazooka"  # "pudzian_bazooka" | "el_primo_mega_turbo" | "el_primo" | "safe_v3"

# Empirically identified exact day-ahead auction forecaster weights (R^2 = 0.99999 across 2023-2024).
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

REVISION_COLS = (
    "rev_load_1_9", "rev_load_1_17",
    "rev_wind_1_9", "rev_wind_1_17",
    "rev_solar_1_9", "rev_solar_1_17",
    "rev_da_res_1_9", "rev_da_res_1_17",
)

PHYS_TARGETS_ORDER = ("load_err", "wind_err", "solar_err", "th_gap")
META_FEATURE_COLS = (
    "mean_abs_sp_agg", "max_abs_sp_agg", "mean_sp_agg",
    "mean_abs_sp_v3", "agree_frac", "model_disagree",
    "mean_util", "max_util",
    "pregate_sp24", "abs_pregate_sp24", "pregate_std24", "pregate_std7d",
    "trend_agree_frac",
)


@dataclass(frozen=True)
class FairValueModel:
    """Complete V7 Aggressive Recency-Physical + Safe V3 Anchor + Walk-Forward Meta-Switcher bundle."""

    da_ridge: Pipeline
    da_hgb: HistGradientBoostingRegressor
    phys_models: dict[str, tuple[Pipeline, HistGradientBoostingRegressor, float, float]]
    balancing_law: Ridge
    spread_ridge: Pipeline
    spread_huber: Pipeline
    spread_hgb: HistGradientBoostingRegressor
    v3_spread_ridge: Pipeline
    v3_spread_hgb: HistGradientBoostingRegressor
    meta_switcher: Pipeline | None
    da_columns: tuple[str, ...]
    spread_columns: tuple[str, ...]
    v3_columns: tuple[str, ...]
    pudzian: PudzianBazookaModel | None = None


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
    """Compute hourly forecast revisions (latest 1h run minus 9h and 17h pre-gate runs) from forecast rows."""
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
        "provider": df.loc[mask, "forecaster"].to_numpy(),
        "val": pd.to_numeric(df.loc[mask, "value_mw"], errors="coerce").to_numpy(),
        "age": np.where(hbg.loc[mask] <= 5.0, "1h", np.where(hbg.loc[mask] <= 13.0, "9h", "17h")),
    })
    hr = sub.groupby(["hour", "tech", "provider", "age"], sort=False)["val"].mean().unstack("age")
    if "1h" not in hr.columns:
        return pd.DataFrame(columns=list(REVISION_COLS))
    hr["d9"] = hr["1h"] - hr["9h"] if "9h" in hr.columns else np.nan
    hr["d17"] = hr["1h"] - hr["17h"] if "17h" in hr.columns else np.nan
    agg = hr[["d9", "d17"]].groupby(level=["hour", "tech"]).mean().unstack("tech")
    out = pd.DataFrame(index=agg.index.sort_values())
    for tech in ("load", "wind", "solar"):
        out[f"rev_{tech}_1_9"] = agg[("d9", tech)] if ("d9", tech) in agg.columns else np.nan
        out[f"rev_{tech}_1_17"] = agg[("d17", tech)] if ("d17", tech) in agg.columns else np.nan
    out["rev_da_res_1_9"] = out["rev_load_1_9"] - out["rev_wind_1_9"] - out["rev_solar_1_9"]
    out["rev_da_res_1_17"] = out["rev_load_1_17"] - out["rev_wind_1_17"] - out["rev_solar_1_17"]
    out.index.name = "delivery_utc"
    return out[list(REVISION_COLS)]


def load_revisions(archive_dir: Path) -> pd.DataFrame:
    """Load cached hourly forecast revisions from the historical archive (computes and caches once)."""
    cache_path = archive_dir / "revisions_hourly_v3.parquet"
    if cache_path.exists():
        rev = pd.read_parquet(cache_path)
        rev.index = pd.to_datetime(rev.index, utc=True)
        return rev
    src = archive_dir / "forecasts"
    if not src.exists():
        return pd.DataFrame(columns=list(REVISION_COLS))
    raw = pd.read_parquet(src, columns=["technology", "forecaster", "create_date_utc", "value_date_utc", "value_mw"])
    rev = compute_revisions_from_rows(raw)
    try:
        rev.to_parquet(cache_path)
    except OSError:
        pass
    return rev


def attach_revisions(frame: pd.DataFrame, revisions: pd.DataFrame | None) -> pd.DataFrame:
    """Left-join hourly forecast revision columns onto a delivery-indexed DataFrame."""
    out = frame.copy()
    if revisions is None or revisions.empty:
        for col in REVISION_COLS:
            if col not in out.columns:
                out[col] = np.nan
        return out
    aligned = revisions[~revisions.index.duplicated(keep="last")]
    for col in REVISION_COLS:
        if col in aligned.columns:
            out[col] = aligned[col].reindex(out.index).to_numpy(dtype=float)
        elif col not in out.columns:
            out[col] = np.nan
    return out


def _provider_columns(frame: pd.DataFrame, source: str) -> list[str]:
    """Return all forecast-provider columns for load, wind or solar without hardcoding provider names."""
    prefix = f"{source}_"
    excluded = {f"{source}_mw", f"{source}_installed_mw", f"{source}_std", f"{source}_cf"}
    return sorted(
        col for col in frame.columns
        if col.startswith(prefix) and col not in excluded and not col.endswith("_installed_mw")
    )


def _da_weighted(frame: pd.DataFrame, source: str) -> tuple[pd.Series, pd.Series, pd.DataFrame]:
    """Return (da_weighted_forecast, equal_mean_forecast, provider_df) for load, wind or solar."""
    cols = _provider_columns(frame, source)
    if not cols:
        empty = pd.Series(np.nan, index=frame.index, dtype=float)
        return empty, empty, pd.DataFrame(index=frame.index)
    providers = frame[cols].astype(float)
    eq_mean = providers.mean(axis=1)
    weights = DA_WEIGHTS.get(source, {})
    w_vec = np.array([weights.get(c, 0.0) for c in cols], dtype=float)
    if w_vec.sum() > 0:
        w_vec = w_vec / w_vec.sum()
        vals = providers.to_numpy(dtype=float)
        mask = np.isfinite(vals)
        num = np.where(mask, vals * w_vec, 0.0).sum(axis=1)
        den = np.where(mask, w_vec, 0.0).sum(axis=1)
        da_w = pd.Series(np.where(den > 0, num / np.where(den > 0, den, 1.0), np.nan), index=frame.index)
    else:
        da_w = eq_mean
    return da_w, eq_mean, providers


def _pit_physical_lags(target_index: pd.DatetimeIndex, history: pd.DataFrame | None) -> pd.DataFrame:
    """Compute strictly point-in-time DA anchors and PURE PHYSICAL forecast-error lags known at noon UTC gate."""
    out = pd.DataFrame(index=target_index)
    base_cols = [
        "dm1_da_mean", "dm1_da_same_h",
        "dm1_morn_load_err", "dm1_morn_wind_err", "dm1_late_wind_err",
        "dm1_morn_solar_err", "dm1_morn_th_err", "dm1_morn_rl_err", "dm1_morn_rl_x_early",
    ]
    roll_cols = [
        f"r{w}_{name}_err"
        for name in ("load", "wind", "solar", "th", "rl")
        for w in (3, 7, 14, 30)
    ]
    if history is None or history.empty:
        for col in base_cols + roll_cols:
            out[col] = np.nan
        return out

    h = history.sort_index()
    h = h[~h.index.duplicated(keep="last")]
    h_idx = h.index
    h_days = h_idx.normalize()
    h_hours = h_idx.hour
    morn_mask = h_hours <= 11
    late_mask = (h_hours >= 8) & (h_hours <= 11)

    da = pd.to_numeric(h[CLEAR], errors="coerce") if CLEAR in h else pd.Series(np.nan, index=h_idx)
    da_day = da.groupby(h_days).mean()

    prev1 = target_index.normalize() - pd.Timedelta(days=1)
    prev2 = target_index.normalize() - pd.Timedelta(days=2)
    t_hour = target_index.hour

    out["dm1_da_mean"] = da_day.reindex(prev1).to_numpy(dtype=float)
    out["dm1_da_same_h"] = da.reindex(target_index - pd.Timedelta(hours=24)).to_numpy(dtype=float)

    da_wind, _, _ = _da_weighted(h, "wind")
    da_solar, _, _ = _da_weighted(h, "solar")
    da_load, _, _ = _da_weighted(h, "load")
    th_ann = pd.to_numeric(h["thermal_announced_mw"], errors="coerce") if "thermal_announced_mw" in h else pd.Series(np.nan, index=h_idx)

    def _err(actual_col: str, fcast: pd.Series) -> pd.Series:
        if actual_col not in h:
            return pd.Series(np.nan, index=h_idx)
        return pd.to_numeric(h[actual_col], errors="coerce") - fcast

    l_err = _err("demand_mw", da_load)
    w_err = _err("wind_mw", da_wind)
    s_err = _err("solar_mw", da_solar)
    t_err = _err("thermal_available_mw", th_ann)
    rl_err = l_err - w_err - s_err

    out["dm1_morn_load_err"] = l_err.loc[morn_mask].groupby(h_days[morn_mask]).mean().reindex(prev1).to_numpy(dtype=float)
    out["dm1_morn_wind_err"] = w_err.loc[morn_mask].groupby(h_days[morn_mask]).mean().reindex(prev1).to_numpy(dtype=float)
    out["dm1_late_wind_err"] = w_err.loc[late_mask].groupby(h_days[late_mask]).mean().reindex(prev1).to_numpy(dtype=float)
    out["dm1_morn_solar_err"] = s_err.loc[morn_mask].groupby(h_days[morn_mask]).mean().reindex(prev1).to_numpy(dtype=float)
    out["dm1_morn_th_err"] = t_err.loc[morn_mask].groupby(h_days[morn_mask]).mean().reindex(prev1).to_numpy(dtype=float)
    out["dm1_morn_rl_err"] = rl_err.loc[morn_mask].groupby(h_days[morn_mask]).mean().reindex(prev1).to_numpy(dtype=float)
    out["dm1_morn_rl_x_early"] = out["dm1_morn_rl_err"] * np.exp(-t_hour / 12.0)

    for name, ser in (("load", l_err), ("wind", w_err), ("solar", s_err), ("th", t_err), ("rl", rl_err)):
        daily = ser.groupby(h_days).mean()
        for w in (3, 7, 14, 30):
            r = daily.rolling(w, min_periods=max(1, w // 3)).mean()
            out[f"r{w}_{name}_err"] = r.reindex(prev2).to_numpy(dtype=float)
    return out


def compute_pit_pregate_signals(target_index: pd.DatetimeIndex, history: pd.DataFrame | None) -> pd.DataFrame:
    """Compute strictly PIT pre-gate realized spread momentum and volatility known before D-1 12:00 UTC.

    Uses only hours finishing by D-1 11:00 UTC (delivery timestamp <= D-1 10:00 UTC, 1h safety buffer).
    """
    out = pd.DataFrame(index=target_index)
    for col in ("pregate_sp24", "pregate_std24", "pregate_std7d"):
        out[col] = np.nan
    if history is None or history.empty or CLEAR not in history or SETTLE not in history:
        return out
    h = history.sort_index()
    h = h[~h.index.duplicated(keep="last")]
    sp = (pd.to_numeric(h[SETTLE], errors="coerce") - pd.to_numeric(h[CLEAR], errors="coerce")).clip(-140.0, 140.0)
    roll24_mean = sp.rolling(24, min_periods=18).mean()
    roll24_std = sp.rolling(24, min_periods=18).std()
    roll168_std = sp.rolling(168, min_periods=72).std()
    gate_anchor = target_index.normalize() - pd.Timedelta(hours=14)  # D-1 10:00 UTC
    out["pregate_sp24"] = roll24_mean.reindex(gate_anchor).to_numpy(dtype=float)
    out["pregate_std24"] = roll24_std.reindex(gate_anchor).to_numpy(dtype=float)
    out["pregate_std7d"] = roll168_std.reindex(gate_anchor).to_numpy(dtype=float)
    return out


def build_feature_matrices(
    frame: pd.DataFrame,
    history_context: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build (X_da, X_spread) strictly gate-aligned feature matrices (V7 enhanced physical set)."""
    idx = frame.index
    da_wind, eq_wind, p_wind = _da_weighted(frame, "wind")
    da_solar, eq_solar, p_solar = _da_weighted(frame, "solar")
    da_load, eq_load, p_load = _da_weighted(frame, "load")
    da_res = da_load - da_wind - da_solar

    th = frame["thermal_announced_mw"].astype(float) if "thermal_announced_mw" in frame else pd.Series(np.nan, index=idx)
    margin = th - da_res
    util = da_res / np.clip(th, 1.0, None)

    hour = idx.hour
    doy = idx.dayofyear
    day_key = idx.normalize()
    ctx = history_context if history_context is not None else frame
    lags = _pit_physical_lags(idx, ctx)

    # 1. Pure-physical stationary spread features (NO raw fuel levels, NO lagged prices/spreads).
    xs = pd.DataFrame(index=idx)
    xs["da_wind"] = da_wind
    xs["da_solar"] = da_solar
    xs["da_load"] = da_load
    xs["da_res"] = da_res
    xs["wind_eq_minus_da"] = eq_wind - da_wind
    xs["solar_eq_minus_da"] = eq_solar - da_solar
    xs["load_eq_minus_da"] = eq_load - da_load
    for tech, da_w, prov in (("wind", da_wind, p_wind), ("solar", da_solar, p_solar), ("load", da_load, p_load)):
        xs[f"{tech}_std"] = prov.std(axis=1) if not prov.empty else np.nan
        for col in prov.columns:
            xs[f"{col}_diff_da"] = prov[col] - da_w

    xs["thermal"] = th
    xs["thermal_margin"] = margin
    xs["util"] = util
    if "solar_installed_mw" in frame:
        xs["solar_cf"] = eq_solar / np.clip(frame["solar_installed_mw"].astype(float), 1.0, None)
    if "wind_installed_mw" in frame:
        xs["wind_cf"] = eq_wind / np.clip(frame["wind_installed_mw"].astype(float), 1.0, None)

    xs["da_res_ramp_1h"] = da_res.groupby(day_key).diff().fillna(0.0)
    xs["pos_res_ramp_1h"] = xs["da_res_ramp_1h"].clip(lower=0.0)
    xs["da_res_ramp_next"] = da_res.groupby(day_key).shift(-1).sub(da_res).fillna(0.0)
    xs["load_ramp_1h"] = da_load.groupby(day_key).diff().fillna(0.0)
    xs["solar_ramp_1h"] = da_solar.groupby(day_key).diff().fillna(0.0)
    xs["wind_ramp_1h"] = da_wind.groupby(day_key).diff().fillna(0.0)

    for col in REVISION_COLS:
        xs[col] = frame[col].astype(float) if col in frame else np.nan

    xs["hour"] = hour.astype(float)
    xs["hour_sin"] = np.sin(2 * np.pi * hour / 24)
    xs["hour_cos"] = np.cos(2 * np.pi * hour / 24)
    xs["hour_sin2"] = np.sin(4 * np.pi * hour / 24)
    xs["hour_cos2"] = np.cos(4 * np.pi * hour / 24)
    xs["weekend"] = (idx.dayofweek >= 5).astype(float)
    xs["doy_sin"] = np.sin(2 * np.pi * doy / 365.25)
    xs["doy_cos"] = np.cos(2 * np.pi * doy / 365.25)
    xs["doy_sin2"] = np.sin(4 * np.pi * doy / 365.25)
    xs["doy_cos2"] = np.cos(4 * np.pi * doy / 365.25)
    hour_dummies = pd.DataFrame(
        {f"h_{h_val}": (hour == h_val).astype(float) for h_val in range(24)},
        index=idx,
    )
    lag_sp = lags[[col for col in lags.columns if not col.startswith("dm1_da_")]]
    xs = pd.concat([xs, hour_dummies, lag_sp], axis=1)

    # V7 zero-API enhancements: daily context, scarcity kinks, weather-scarcity interactions, thermal jumps
    xs["day_mean_util"] = xs["util"].groupby(day_key).transform("mean")
    xs["day_max_util"] = xs["util"].groupby(day_key).transform("max")
    xs["day_min_util"] = xs["util"].groupby(day_key).transform("min")
    xs["day_mean_solar"] = xs["da_solar"].groupby(day_key).transform("mean")
    xs["day_mean_wind"] = xs["da_wind"].groupby(day_key).transform("mean")
    xs["day_mean_res"] = xs["da_res"].groupby(day_key).transform("mean")
    xs["day_wind_eq_m_da"] = xs["wind_eq_minus_da"].groupby(day_key).transform("mean")
    xs["day_solar_eq_m_da"] = xs["solar_eq_minus_da"].groupby(day_key).transform("mean")
    xs["day_load_eq_m_da"] = xs["load_eq_minus_da"].groupby(day_key).transform("mean")

    u = xs["util"].fillna(0.35)
    xs["u_low_20"] = np.maximum(0.0, 0.20 - u)
    xs["u_mid_20_30"] = ((u >= 0.20) & (u < 0.30)).astype(float)
    xs["u_high_40"] = np.maximum(0.0, u - 0.40)
    xs["u_high_48"] = np.maximum(0.0, u - 0.48)
    xs["wind_x_util"] = xs["da_wind"] * u
    xs["solar_x_util"] = xs["da_solar"] * u
    xs["wind_std_x_util"] = xs["wind_std"] * u

    h_sorted = ctx.sort_index()
    h_sorted = h_sorted[~h_sorted.index.duplicated(keep="last")]
    th_all = pd.to_numeric(h_sorted["thermal_announced_mw"], errors="coerce") if "thermal_announced_mw" in h_sorted else pd.Series(dtype=float)
    th_day = th_all.groupby(h_sorted.index.normalize()).mean() if not th_all.empty else pd.Series(dtype=float)
    cur_th_day = xs["thermal"].groupby(day_key).mean()
    th_day_full = th_day.combine_first(cur_th_day).sort_index()
    xs["th_jump_1d"] = xs["thermal"] - th_day_full.reindex(day_key - pd.Timedelta(days=1)).to_numpy(dtype=float)
    xs["th_jump_3d"] = xs["thermal"] - th_day_full.reindex(day_key - pd.Timedelta(days=3)).to_numpy(dtype=float)

    # 2. Lean Day-ahead clearing price features (exact V4/V3 lean specification).
    xd = pd.DataFrame(index=idx)
    xd["da_wind"] = da_wind
    xd["da_solar"] = da_solar
    xd["da_load"] = da_load
    xd["da_res"] = da_res
    xd["thermal"] = th
    xd["thermal_margin"] = margin
    xd["util"] = util
    xd["hour_sin"] = xs["hour_sin"]
    xd["hour_cos"] = xs["hour_cos"]
    xd["weekend"] = xs["weekend"]
    xd["doy_sin"] = xs["doy_sin"]
    xd["doy_cos"] = xs["doy_cos"]
    for name in COMMODITIES:
        xd[name] = frame[name].astype(float) if name in frame else np.nan
    xd["gas_mc"] = xd["gas"] / 0.55 + 0.37 * xd["co2"]
    xd["coal_mc"] = xd["coal"] / 0.38 + 0.90 * xd["co2"]
    xd["dm1_da_mean"] = lags["dm1_da_mean"]
    xd["dm1_da_same_h"] = lags["dm1_da_same_h"]
    return xd, xs


def _reg_hgb(seed: int = 17) -> HistGradientBoostingRegressor:
    """Regularized HGB validated to prevent wind_err/load_err overfitting."""
    return HistGradientBoostingRegressor(
        max_iter=250,
        learning_rate=0.03,
        max_leaf_nodes=12,
        min_samples_leaf=100,
        l2_regularization=30.0,
        early_stopping=False,
        random_state=seed,
    )


def _recency_weights(index: pd.DatetimeIndex, half_life_days: float = RECENCY_HALF_LIFE_DAYS) -> np.ndarray:
    """Compute normalized exponential recency weights decaying with half_life_days."""
    age_days = ((index.max() - index).total_seconds() / 86400.0).to_numpy(dtype=float)
    sw = np.power(0.5, age_days / half_life_days)
    return sw / np.mean(sw)


def _fit_v7_core(
    clean: pd.DataFrame,
    xs: pd.DataFrame,
    half_life_days: float = RECENCY_HALF_LIFE_DAYS,
) -> tuple[dict, Ridge, Pipeline, Pipeline, HistGradientBoostingRegressor]:
    """Fit V7 recency-weighted physical sub-models, balancing law, and direct spread ensemble."""
    y_da = clean[CLEAR].to_numpy(dtype=float)
    y_sp = (clean[SETTLE].to_numpy(dtype=float) - y_da)
    y_sp_clip = np.clip(y_sp, -SPREAD_CLIP, SPREAD_CLIP)
    sw = _recency_weights(clean.index, half_life_days)

    da_wind, _, _ = _da_weighted(clean, "wind")
    da_solar, _, _ = _da_weighted(clean, "solar")
    da_load, _, _ = _da_weighted(clean, "load")
    th_ann = pd.to_numeric(clean["thermal_announced_mw"], errors="coerce") if "thermal_announced_mw" in clean else pd.Series(np.nan, index=clean.index)

    def _phys_err(col: str, ref: pd.Series) -> pd.Series:
        if col not in clean:
            return pd.Series(np.nan, index=clean.index)
        return pd.to_numeric(clean[col], errors="coerce") - ref

    spec = {
        "load_err": (_phys_err("demand_mw", da_load), 0.80, 0.20, 600.0),
        "wind_err": (_phys_err("wind_mw", da_wind), 0.80, 0.20, 800.0),
        "solar_err": (_phys_err("solar_mw", da_solar), 0.50, 0.50, 500.0),
        "th_gap": (_phys_err("thermal_available_mw", th_ann), 0.50, 0.50, 500.0),
    }

    phys_models: dict[str, tuple[Pipeline, HistGradientBoostingRegressor, float, float]] = {}
    actual_phys = pd.DataFrame(index=clean.index)
    for name in PHYS_TARGETS_ORDER:
        y_ser, w_r, w_h, alpha_r = spec[name]
        actual_phys[name] = y_ser.to_numpy(dtype=float)
        valid = y_ser.notna().to_numpy()
        if valid.sum() < 200:
            continue
        yv = y_ser.to_numpy(dtype=float)[valid]
        lo, hi = np.nanpercentile(yv, [0.5, 99.5])
        yv_c = np.clip(yv, lo, hi)
        xv = xs.iloc[valid]
        swv = sw[valid]
        rm = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=alpha_r))
        rm.fit(xv, yv_c, ridge__sample_weight=swv)
        hm = _reg_hgb(seed=17)
        hm.fit(xv, yv_c, sample_weight=swv)
        phys_models[name] = (rm, hm, w_r, w_h)

    valid_law = actual_phys.notna().all(axis=1).to_numpy()
    balancing_law = Ridge(alpha=10.0)
    if valid_law.sum() >= 200 and len(phys_models) == len(PHYS_TARGETS_ORDER):
        balancing_law.fit(
            actual_phys.iloc[valid_law].to_numpy(dtype=float) / 1000.0,
            y_sp_clip[valid_law],
            sample_weight=sw[valid_law],
        )
    else:
        # Fallback nominal balancing slopes (EUR/MWh per GW) if physical actuals are absent
        balancing_law.fit(np.eye(4), np.array([20.0, -20.0, -20.0, -20.0]))

    sp_ridge = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=700.0))
    sp_ridge.fit(xs, y_sp_clip, ridge__sample_weight=sw)
    sp_huber = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), HuberRegressor(alpha=350.0, max_iter=500))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        sp_huber.fit(xs, y_sp, huberregressor__sample_weight=sw)
    sp_hgb = _reg_hgb(seed=17)
    sp_hgb.fit(xs, y_sp_clip, sample_weight=sw)

    return phys_models, balancing_law, sp_ridge, sp_huber, sp_hgb


def _predict_v7_spread(
    xs: pd.DataFrame,
    phys_models: dict,
    balancing_law: Ridge,
    sp_ridge: Pipeline,
    sp_huber: Pipeline,
    sp_hgb: HistGradientBoostingRegressor,
) -> np.ndarray:
    """Predict V7 hybrid spread (50% physical balancing law + 50% direct ensemble)."""
    sp_direct = (
        0.40 * sp_ridge.predict(xs)
        + 0.30 * sp_huber.predict(xs)
        + 0.30 * sp_hgb.predict(xs)
    )
    if len(phys_models) == len(PHYS_TARGETS_ORDER):
        phys_mat = np.column_stack([
            w_r * rm.predict(xs) + w_h * hm.predict(xs)
            for rm, hm, w_r, w_h in (phys_models[name] for name in PHYS_TARGETS_ORDER)
        ])
        sp_phys = balancing_law.predict(phys_mat / 1000.0)
        return 0.50 * sp_phys + 0.50 * sp_direct
    return sp_direct


def _daily_meta_features(
    index: pd.DatetimeIndex,
    sp_agg: np.ndarray,
    sp_v3: np.ndarray,
    util: np.ndarray,
    pre: pd.DataFrame,
) -> pd.DataFrame:
    """Build strictly gate-available daily regime features for the V3 <-> V7 Meta-Switcher."""
    df = pd.DataFrame(
        {
            "sp_agg": sp_agg,
            "sp_v3": sp_v3,
            "util": util,
            "pregate_sp24": pre["pregate_sp24"].to_numpy(dtype=float),
            "pregate_std24": pre["pregate_std24"].to_numpy(dtype=float),
            "pregate_std7d": pre["pregate_std7d"].to_numpy(dtype=float),
        },
        index=index,
    )
    day_key = index.normalize()
    g = df.groupby(day_key)
    feat = pd.DataFrame(index=day_key.unique().sort_values())
    feat["mean_abs_sp_agg"] = g["sp_agg"].apply(lambda s: float(np.nanmean(np.abs(s))))
    feat["max_abs_sp_agg"] = g["sp_agg"].apply(lambda s: float(np.nanmax(np.abs(s))))
    feat["mean_sp_agg"] = g["sp_agg"].mean()
    feat["mean_abs_sp_v3"] = g["sp_v3"].apply(lambda s: float(np.nanmean(np.abs(s))))
    feat["agree_frac"] = g.apply(
        lambda x: float(np.mean(np.sign(x["sp_agg"]) == np.sign(x["sp_v3"]))), include_groups=False
    )
    feat["model_disagree"] = g.apply(
        lambda x: float(np.nanmean(np.abs(x["sp_agg"] - x["sp_v3"]))), include_groups=False
    )
    feat["mean_util"] = g["util"].mean()
    feat["max_util"] = g["util"].max()
    feat["pregate_sp24"] = g["pregate_sp24"].first()
    feat["abs_pregate_sp24"] = feat["pregate_sp24"].abs()
    feat["pregate_std24"] = g["pregate_std24"].first()
    feat["pregate_std7d"] = g["pregate_std7d"].first()
    feat["trend_agree_frac"] = g.apply(
        lambda x: float(np.mean(np.sign(x["pregate_sp24"]) == np.sign(x["sp_agg"]))), include_groups=False
    )
    return feat[list(META_FEATURE_COLS)]


def _fit_oof_meta_switcher(
    clean: pd.DataFrame,
    xd: pd.DataFrame,
    xs: pd.DataFrame,
    v3_cols: list[str],
) -> Pipeline | None:
    """Train the V3 <-> V7 Meta-Switcher strictly on internal time-ordered OOF daily counterfactuals."""
    days = clean.index.normalize().unique().sort_values()
    if len(days) < 160:
        return None
    split_day = days[len(days) // 2]
    tr_mask = clean.index.normalize() < split_day
    val_mask = clean.index.normalize() >= split_day
    if tr_mask.sum() < 1500 or val_mask.sum() < 1500:
        return None

    clean_tr, clean_val = clean.loc[tr_mask], clean.loc[val_mask]
    xd_tr, xd_val = xd.loc[tr_mask], xd.loc[val_mask]
    xs_tr, xs_val = xs.loc[tr_mask], xs.loc[val_mask]

    y_da_tr = clean_tr[CLEAR].to_numpy(dtype=float)
    y_sp_tr = clean_tr[SETTLE].to_numpy(dtype=float) - y_da_tr

    # Lightweight internal OOF proxy models (strictly fit on first half, scored on second half!)
    da_r = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=50.0))
    da_r.fit(xd_tr, y_da_tr)
    da_h = HistGradientBoostingRegressor(max_iter=100, max_leaf_nodes=25, min_samples_leaf=40, l2_regularization=5.0, early_stopping=False, random_state=17)
    da_h.fit(xd_tr, y_da_tr - da_r.predict(xd_tr))
    da_val_hat = da_r.predict(xd_val) + da_h.predict(xd_val)

    pm, law, sr, sh, sg = _fit_v7_core(clean_tr, xs_tr)
    sp_v7_val = _predict_v7_spread(xs_val, pm, law, sr, sh, sg)

    v3_r = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=600.0))
    v3_r.fit(xs_tr[v3_cols], np.clip(y_sp_tr, -SPREAD_CLIP, SPREAD_CLIP))
    v3_h = HistGradientBoostingRegressor(max_iter=120, max_leaf_nodes=18, min_samples_leaf=70, learning_rate=0.05, l2_regularization=10.0, early_stopping=False, random_state=17)
    v3_h.fit(xs_tr[v3_cols], np.clip(y_sp_tr, -SPREAD_CLIP, SPREAD_CLIP))
    sp_v3_val = 0.50 * v3_r.predict(xs_val[v3_cols]) + 0.50 * v3_h.predict(xs_val[v3_cols])

    # Proxy OOF hourly P&L comparison at 180 MW under 1.5x crowding feedback (0.02765 EUR/MWh/MW)
    pre_val = compute_pit_pregate_signals(clean_val.index, clean)
    util_val = xs_val["util"].to_numpy(dtype=float)
    bid_v7, buy_v7, ask_v7, sell_v7 = _build_v7_arrays(
        da_val_hat, sp_v7_val, util_val, pre_val["pregate_sp24"].to_numpy(dtype=float),
        cap_mw=180.0, pred_sp_v3=sp_v3_val,
    )
    bid_v3, buy_v3, ask_v3, sell_v3 = _build_v3_arrays(da_val_hat, sp_v3_val, cap_mw=180.0)

    da_obs = clean_val[CLEAR].to_numpy(dtype=float)[:, None]
    sp_obs = (clean_val[SETTLE].to_numpy(dtype=float) - clean_val[CLEAR].to_numpy(dtype=float))
    net_v7 = (buy_v7 * (bid_v7 > da_obs)).sum(axis=1) - (sell_v7 * (ask_v7 < da_obs)).sum(axis=1)
    net_v3 = (buy_v3 * (bid_v3 > da_obs)).sum(axis=1) - (sell_v3 * (ask_v3 < da_obs)).sum(axis=1)
    pnl_v7 = net_v7 * (sp_obs - CROWDING_OOF_FB * net_v7)
    pnl_v3 = net_v3 * (sp_obs - CROWDING_OOF_FB * net_v3)

    d_key = clean_val.index.normalize()
    d_diff = pd.Series(pnl_v7 - pnl_v3, index=clean_val.index).groupby(d_key).sum()
    meta_X = _daily_meta_features(clean_val.index, sp_v7_val, sp_v3_val, util_val, pre_val).reindex(d_diff.index)
    y_bin = (d_diff > 0.0).astype(int).to_numpy()
    if len(np.unique(y_bin)) < 2:
        return None
    meta_cls = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=0.15, max_iter=500))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        meta_cls.fit(meta_X, y_bin)
    return meta_cls


def fit_settlement(train: pd.DataFrame) -> FairValueModel:
    """Fit V7 Aggressive Recency-Physical + Safe V3 Anchor + OOF Regime Meta-Switcher."""
    clean = train.dropna(subset=[CLEAR, SETTLE]).sort_index()
    xd, xs = build_feature_matrices(clean, history_context=clean)
    y_da = clean[CLEAR].to_numpy(dtype=float)
    y_sp = clean[SETTLE].to_numpy(dtype=float) - y_da
    y_sp_clip = np.clip(y_sp, -SPREAD_CLIP, SPREAD_CLIP)

    # 1. Lean DA clearing model (Ridge + HGB residual)
    da_ridge = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=50.0))
    da_ridge.fit(xd, y_da)
    da_hgb = HistGradientBoostingRegressor(
        max_iter=150, max_leaf_nodes=25, min_samples_leaf=40, l2_regularization=5.0,
        early_stopping=False, random_state=17,
    )
    da_hgb.fit(xd, y_da - da_ridge.predict(xd))

    # 2. V7 Aggressive recency-weighted physical + direct spread engine
    phys_models, balancing_law, sp_ridge, sp_huber, sp_hgb = _fit_v7_core(clean, xs)

    # 3. Safe V3 anchor spread model (unweighted, classic core features)
    v7_extra = {
        "day_mean_util", "day_max_util", "day_min_util", "day_mean_solar", "day_mean_wind",
        "day_mean_res", "day_wind_eq_m_da", "day_solar_eq_m_da", "day_load_eq_m_da",
        "u_low_20", "u_mid_20_30", "u_high_40", "u_high_48",
        "wind_x_util", "solar_x_util", "wind_std_x_util", "th_jump_1d", "th_jump_3d",
    }
    v3_cols = [c for c in xs.columns if c not in v7_extra]
    v3_ridge = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=600.0))
    v3_ridge.fit(xs[v3_cols], y_sp_clip)
    v3_hgb = HistGradientBoostingRegressor(
        max_iter=150, max_leaf_nodes=18, min_samples_leaf=70, learning_rate=0.05, l2_regularization=10.0,
        early_stopping=False, random_state=17,
    )
    v3_hgb.fit(xs[v3_cols], y_sp_clip)

    # 4. Strictly OOF walk-forward Meta-Switcher (V3 <-> V7)
    meta_switcher = _fit_oof_meta_switcher(clean, xd, xs, v3_cols)

    # 5. Pudzian 180 MW Orthogonal Bazooka (full-history nonlinear physics + S_pub proxy)
    pudzian_model = fit_pudzian_bazooka(clean)

    return FairValueModel(
        da_ridge=da_ridge,
        da_hgb=da_hgb,
        phys_models=phys_models,
        balancing_law=balancing_law,
        spread_ridge=sp_ridge,
        spread_huber=sp_huber,
        spread_hgb=sp_hgb,
        v3_spread_ridge=v3_ridge,
        v3_spread_hgb=v3_hgb,
        meta_switcher=meta_switcher,
        da_columns=tuple(xd.columns),
        spread_columns=tuple(xs.columns),
        v3_columns=tuple(v3_cols),
        pudzian=pudzian_model,
    )


def predict_all_components(
    model: FairValueModel,
    outlook: pd.DataFrame,
    history_context: pd.DataFrame | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, pd.DataFrame]:
    """Return (pred_da, pred_sp_v7, pred_sp_v3, scarcity_util, pregate_df)."""
    xd, xs = build_feature_matrices(outlook, history_context=history_context)
    util = xs["util"].to_numpy(dtype=float)
    xd = xd.reindex(columns=model.da_columns)
    xs_v7 = xs.reindex(columns=model.spread_columns)
    xs_v3 = xs.reindex(columns=model.v3_columns)

    pred_da = model.da_ridge.predict(xd) + model.da_hgb.predict(xd)
    pred_sp_v7 = _predict_v7_spread(
        xs_v7, model.phys_models, model.balancing_law,
        model.spread_ridge, model.spread_huber, model.spread_hgb,
    )
    pred_sp_v3 = 0.50 * model.v3_spread_ridge.predict(xs_v3) + 0.50 * model.v3_spread_hgb.predict(xs_v3)
    pre = compute_pit_pregate_signals(outlook.index, history_context)
    return pred_da, pred_sp_v7, pred_sp_v3, util, pre


def predict_components(
    model: FairValueModel,
    outlook: pd.DataFrame,
    history_context: pd.DataFrame | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Backward-compatible wrapper returning (pred_da, pred_sp_v7, scarcity_util)."""
    pred_da, pred_sp_v7, _, util, _ = predict_all_components(model, outlook, history_context=history_context)
    return pred_da, pred_sp_v7, util


def _regime_lambda(util: float) -> float:
    """Return empirically calibrated local auction curve slope (EUR/MWh per MW) by scarcity regime."""
    if not np.isfinite(util):
        return 0.0085
    if util < 0.21:
        return 0.0145  # Nuclear-to-thermal cliff.
    if util < 0.36:
        return 0.0045  # Liquid coal plateau.
    if util < 0.45:
        return 0.0130  # Coal-to-gas cliff.
    if util < 0.53:
        return 0.0068  # Gas plateau.
    return 0.0095  # High scarcity / peaker slope.


def _rung_weights(profile: str, n: int) -> np.ndarray:
    """Return normalized per-rung MW weights for an n-rung ladder."""
    if n <= 1:
        return np.ones(max(1, n), dtype=float)
    if profile == "equal":
        w = np.ones(n, dtype=float)
    elif profile == "front":
        w = np.linspace(1.5, 0.5, n, dtype=float)
    elif profile == "back":
        w = np.linspace(0.55, 1.65, n, dtype=float)
    else:
        raise ValueError(f"Unknown weight profile: {profile}")
    return w / w.sum()


def _build_v3_arrays(
    pred_da: np.ndarray,
    pred_sp_v3: np.ndarray,
    cap_mw: float,
    n_rungs: int = MAX_LADDER_RUNGS,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Build Safe V3 anchor limit and volume arrays of shape (H, n_rungs)."""
    n = len(pred_da)
    center = (pred_da + pred_sp_v3)[:, None]
    offsets = np.array([4.5]) if n_rungs == 1 else (4.5 + 30.5 * np.linspace(0.0, 1.0, n_rungs) ** 1.35)
    bid = center - offsets[None, :]
    ask = center + offsets[None, :]
    mw = np.full((n, n_rungs), cap_mw / max(1, n_rungs), dtype=float)
    return bid, mw, ask, mw.copy()


def _build_v7_arrays(
    pred_da: np.ndarray,
    pred_sp: np.ndarray,
    util: np.ndarray,
    pregate_sp24: np.ndarray,
    cap_mw: float,
    n_rungs: int = MAX_LADDER_RUNGS,
    pred_sp_v3: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Build V7 El Primo 180 MW crowding-aware limit and volume arrays of shape (H, n_rungs)."""
    n = len(pred_da)
    high_cap = cap_mw > 90.0  # Phase 4 (180 MW): 3x self-impact + 3x rival crowding shield
    k_base_scale = K_SCALE_180 if high_cap else 1.05
    base_margin = MARGIN_180_CROWD if high_cap else MARGIN
    w_base = _rung_weights("back" if high_cap else "equal", n_rungs)
    w_turbo = _rung_weights("equal" if high_cap else "front", n_rungs)
    sp_v3_arr = pred_sp if pred_sp_v3 is None else np.asarray(pred_sp_v3, dtype=float)

    bid = np.empty((n, n_rungs), dtype=float)
    ask = np.empty((n, n_rungs), dtype=float)
    buy_mw = np.empty((n, n_rungs), dtype=float)
    sell_mw = np.empty((n, n_rungs), dtype=float)

    for i in range(n):
        c_da = float(pred_da[i])
        s_i = float(pred_sp[i])
        s3_i = float(sp_v3_arr[i])
        u_i = float(util[i]) if np.isfinite(util[i]) else np.nan
        p_i = float(pregate_sp24[i]) if np.isfinite(pregate_sp24[i]) else np.nan

        trig_trend = (
            np.isfinite(p_i) and np.isfinite(s_i)
            and abs(p_i) >= TREND_THRESH and abs(s_i) >= TREND_SP_MIN
            and np.sign(p_i) == np.sign(s_i)
        )
        trig_conv = np.isfinite(s_i) and abs(s_i) >= CONV_THRESH
        trig_triple = trig_trend and np.isfinite(s3_i) and (np.sign(s3_i) == np.sign(s_i))
        disagree = (
            np.isfinite(s_i) and np.isfinite(s3_i)
            and (np.sign(s_i) != np.sign(s3_i)) and (abs(s3_i) > DISAGREE_V3_THRESH)
        )
        is_flat = np.isfinite(s_i) and (abs(s_i) < FLAT_THRESH)

        beta_i = (
            BETA_EFF
            + (BETA_BOOST if (trig_trend or trig_conv) else 0.0)
            + (TRIPLE_AGREE_BETA_BOOST if trig_triple else 0.0)
        )
        denom = max(0.15, 1.0 - beta_i)
        p_be = c_da + float(np.clip(s_i / denom, -REACH_CAP, REACH_CAP))
        lam = _regime_lambda(u_i)
        k_base = lam * (2.0 * (1.0 + IMPACT_BETA) / denom - 1.0) * k_base_scale

        mb = base_margin / denom
        ms = base_margin / denom
        kb = k_base
        ks = k_base
        base_frac = FLAT_CAP_FRAC_180 if (is_flat and high_cap) else 1.0
        wb = w_base * (cap_mw * base_frac)
        ws = w_base * (cap_mw * base_frac)

        if disagree and not trig_trend:
            mb = DISAGREE_MARGIN / denom
            ms = DISAGREE_MARGIN / denom
            d_frac = DISAGREE_CAP_FRAC_180 if high_cap else 0.85
            wb = w_base * (cap_mw * d_frac)
            ws = w_base * (cap_mw * d_frac)
        elif trig_trend:
            m_use = TRIPLE_TREND_MARGIN if trig_triple else TREND_MARGIN
            if s_i > 0:
                mb, ms = m_use / denom, TREND_OPP_MARGIN / denom
                kb = k_base * TREND_K_SCALE
                wb, ws = w_turbo * cap_mw, w_base * (cap_mw * OPP_CAP_FRAC)
            else:
                ms, mb = m_use / denom, TREND_OPP_MARGIN / denom
                ks = k_base * TREND_K_SCALE
                ws, wb = w_turbo * cap_mw, w_base * (cap_mw * OPP_CAP_FRAC)
        elif trig_conv:
            if s_i > 0:
                mb, ms = CONV_MARGIN / denom, CONV_OPP_MARGIN / denom
                kb = k_base * CONV_K_SCALE
                wb, ws = w_turbo * cap_mw, w_base * (cap_mw * OPP_CAP_FRAC)
            else:
                ms, mb = CONV_MARGIN / denom, CONV_OPP_MARGIN / denom
                ks = k_base * CONV_K_SCALE
                ws, wb = w_turbo * cap_mw, w_base * (cap_mw * OPP_CAP_FRAC)

        if n_rungs == 1:
            b_i = np.array([p_be - mb], dtype=float)
            a_i = np.array([p_be + ms], dtype=float)
        else:
            q_b = np.cumsum(wb) - 0.5 * wb
            q_s = np.cumsum(ws) - 0.5 * ws
            b_i = p_be - mb - kb * q_b
            a_i = p_be + ms + ks * q_s

        if b_i[0] >= a_i[0]:
            mid = 0.5 * (b_i[0] + a_i[0])
            b_i = b_i - (b_i[0] - (mid - 0.25))
            a_i = a_i + ((mid + 0.25) - a_i[0])

        bid[i], ask[i], buy_mw[i], sell_mw[i] = b_i, a_i, wb, ws
    return bid, buy_mw, ask, sell_mw


def validate_orders(brief: dict, orders) -> list[Order]:
    """Validate orders against brief constraints using integer-kW volume accounting and 0.0001 EUR rounding."""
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


def _split_cap_mw(cap_mw: float, n_rungs: int) -> list[float]:
    """Split a side's MW cap across n_rungs in exact kW increments so the sum never exceeds cap_mw."""
    total_kw = int(math.floor(cap_mw * 1000.0 + 1e-9))
    if total_kw <= 0 or n_rungs <= 0:
        return []
    n_rungs = min(n_rungs, total_kw)
    base, extra = divmod(total_kw, n_rungs)
    return [(base + (1 if i < extra else 0)) / 1000.0 for i in range(n_rungs)]


def build_v7_orders(
    brief: dict,
    pred_da: np.ndarray,
    pred_sp_v7: np.ndarray,
    pred_sp_v3: np.ndarray | None = None,
    util: np.ndarray | None = None,
    pregate_sp24: np.ndarray | None = None,
    meta_weight_per_hour: np.ndarray | None = None,
    *,
    cap_fraction: float = 1.0,
    mode: str = DEFAULT_MODE,
) -> tuple[Order, ...]:
    """Build validated V7 Aggressive or Meta-Turbo (V3 <-> V7 blended) order book."""
    caps = brief["order_constraints"]
    max_rows = min(int(caps["max_orders_per_side_per_product"]), MAX_LADDER_RUNGS)
    if max_rows <= 0:
        return ()
    buy_cap = max(0.0, float(caps["max_buy_mw_per_product"]) * cap_fraction)
    sell_cap = max(0.0, float(caps["max_sell_mw_per_product"]) * cap_fraction)
    cap_ref = max(buy_cap, sell_cap)
    n = len(pred_da)

    util_arr = np.full(n, np.nan) if util is None else np.asarray(util, dtype=float)
    pre_arr = np.full(n, np.nan) if pregate_sp24 is None else np.asarray(pregate_sp24, dtype=float)
    sp_v3_arr = pred_sp_v7 if pred_sp_v3 is None else np.asarray(pred_sp_v3, dtype=float)

    bid_v7, buy_v7, ask_v7, sell_v7 = _build_v7_arrays(
        pred_da, pred_sp_v7, util_arr, pre_arr, cap_ref, max_rows, pred_sp_v3=sp_v3_arr
    )
    bid_v3, buy_v3, ask_v3, sell_v3 = _build_v3_arrays(pred_da, sp_v3_arr, cap_ref, max_rows)

    if mode in ("aggressive", "el_primo"):
        w_agg = np.ones(n, dtype=float)
    elif mode == "safe_v3":
        w_agg = np.zeros(n, dtype=float)
    else:
        w_agg = np.full(n, 0.78, dtype=float) if meta_weight_per_hour is None else np.asarray(meta_weight_per_hour, dtype=float)

    wa = w_agg[:, None]
    wb = 1.0 - wa
    bid = wa * bid_v7 + wb * bid_v3
    ask = wa * ask_v7 + wb * ask_v3
    buy_mw = (wa * buy_v7 + wb * buy_v3) * (buy_cap / cap_ref if cap_ref > 0 else 0.0)
    sell_mw = (wa * sell_v7 + wb * sell_v3) * (sell_cap / cap_ref if cap_ref > 0 else 0.0)

    orders: list[Order] = []
    for i, delivery in enumerate(brief["products"]):
        if not (np.isfinite(pred_da[i]) and np.isfinite(pred_sp_v7[i])):
            continue
        b_i, a_i = bid[i].copy(), ask[i].copy()
        if b_i[0] >= a_i[0]:
            mid = 0.5 * (b_i[0] + a_i[0])
            b_i = b_i - (b_i[0] - (mid - 0.25))
            a_i = a_i + ((mid + 0.25) - a_i[0])
        for p, v in zip(b_i, buy_mw[i]):
            if v >= MIN_ORDER_MW and np.isfinite(p):
                orders.append(Order(delivery, "buy", float(p), float(v)))
        for p, v in zip(a_i, sell_mw[i]):
            if v >= MIN_ORDER_MW and np.isfinite(p):
                orders.append(Order(delivery, "sell", float(p), float(v)))
    return tuple(validate_orders(brief, orders))


def build_bayesian_orders(
    brief: dict,
    pred_da: np.ndarray,
    pred_sp: np.ndarray,
    util: np.ndarray | None = None,
    *,
    cap_fraction: float = 1.0,
) -> tuple[Order, ...]:
    """Backward-compatible entry point delegating to V7 aggressive execution."""
    return build_v7_orders(brief, pred_da, pred_sp, util=util, cap_fraction=cap_fraction, mode="aggressive")


def plan_orders(
    model: FairValueModel,
    brief: dict,
    commodities: pd.DataFrame | None = None,
    *,
    history_context: pd.DataFrame | None = None,
    revisions: pd.DataFrame | None = None,
    cap_fraction: float = 1.0,
    mode: str = DEFAULT_MODE,
) -> list[Order]:
    """Build the complete validated book (default: Pudzian 180 MW Orthogonal Bazooka w/ V7 fallback)."""
    outlook = indexed(pd.DataFrame(brief["outlook"])).reindex(brief["products"])
    outlook = attach_commodities(outlook, commodities)
    outlook = attach_revisions(outlook, revisions)

    if mode == "pudzian_bazooka" and model.pudzian is not None:
        try:
            xd, _ = build_feature_matrices(outlook, history_context=history_context)
            pred_da = model.da_ridge.predict(xd.reindex(columns=model.da_columns)) + model.da_hgb.predict(
                xd.reindex(columns=model.da_columns)
            )
            edge, _, tail_mult, diag = predict_pudzian_edge(
                model.pudzian, outlook, history_context=history_context
            )
            raw_orders = build_pudzian_orders(
                brief,
                pred_da,
                edge,
                diag["util"].to_numpy(dtype=float),
                tail_mult,
                cap_fraction=cap_fraction,
            )
            return list(validate_orders(brief, raw_orders))
        except Exception as err:
            warnings.warn(f"Pudzian Bazooka fallback to el_primo_mega_turbo: {err!r}", RuntimeWarning)
            mode = "el_primo_mega_turbo"

    pred_da, pred_sp_v7, pred_sp_v3, util, pre = predict_all_components(
        model, outlook, history_context=history_context
    )

    meta_w = None
    if mode in ("meta_turbo", "el_primo_mega_turbo") and model.meta_switcher is not None:
        daily_feat = _daily_meta_features(outlook.index, pred_sp_v7, pred_sp_v3, util, pre)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            p_day = pd.Series(
                model.meta_switcher.predict_proba(daily_feat)[:, 1],
                index=daily_feat.index,
            )
        p_hr = p_day.reindex(outlook.index.normalize()).to_numpy(dtype=float)
        meta_w = np.clip(META_MIN_WEIGHT + (META_MAX_WEIGHT - META_MIN_WEIGHT) * p_hr, META_MIN_WEIGHT, META_MAX_WEIGHT)

    return list(
        build_v7_orders(
            brief, pred_da, pred_sp_v7, pred_sp_v3, util,
            pregate_sp24=pre["pregate_sp24"].to_numpy(dtype=float),
            meta_weight_per_hour=meta_w,
            cap_fraction=cap_fraction,
            mode=mode,
        )
    )


def _replay_fills(orders, clearing):
    """Return signed hourly MWh at historical clearing and under the €5/MWh adverse shift."""
    frame = pd.DataFrame(
        [(o.delivery_utc, o.side == "buy", o.price_eur_mwh, o.volume_mw) for o in orders],
        columns=["delivery", "buy", "limit", "mw"],
    )
    if frame.empty:
        zero = pd.Series(0.0, index=clearing.index)
        return zero, zero.copy()
    frame = frame.set_index("delivery")
    sign = np.where(frame["buy"], 1, -1)
    edge = sign * (frame["limit"] - clearing.reindex(frame.index).to_numpy())
    signed_mwh = sign * frame["mw"]
    filled = signed_mwh.where(edge > 0, 0.).groupby(level=0).sum()
    stressed = signed_mwh.where(edge > 5, 0.).groupby(level=0).sum()
    return filled.reindex(clearing.index, fill_value=0.), stressed.reindex(clearing.index, fill_value=0.)


def replay(history: pd.DataFrame, commodities: pd.DataFrame | None = None, revisions: pd.DataFrame | None = None):
    """Offline expanding walk-forward replay of V7 Meta-Turbo on archived gate outlooks."""
    full = attach_revisions(attach_commodities(history, commodities), revisions)
    caps_60mw = dict(price_floor_eur_mwh=-500., price_cap_eur_mwh=1200., max_orders_per_side_per_product=10,
                     max_buy_mw_per_product=60., max_sell_mw_per_product=60.)
    caps_180mw = dict(price_floor_eur_mwh=-500., price_cap_eur_mwh=1200., max_orders_per_side_per_product=10,
                      max_buy_mw_per_product=180., max_sell_mw_per_product=180.)
    labels = full.dropna(subset=[CLEAR, SETTLE])
    for start, end in [("2024-01-01", "2024-07-01"), ("2024-07-01", "2025-01-01")]:
        future = labels.loc[(labels.index >= start) & (labels.index < end)]
        gate = pd.Timestamp(start, tz="UTC") - pd.Timedelta(hours=12)
        train = labels.loc[labels.index + pd.Timedelta(hours=1) <= gate]
        model = fit_settlement(train)
        pred_da, pred_sp_v7, pred_sp_v3, util, pre = predict_all_components(model, future, history_context=labels)
        edge_p, p_pudzian, tail_p, diag_p = predict_pudzian_edge(model.pudzian, future, history_context=labels)
        print(f"\n{start} to {end} exclusive | train={len(train)} scored={len(future)} | "
              f"DA_MAE={np.abs(future[CLEAR] - pred_da).mean():.2f} "
              f"corr(v7_sp)={np.corrcoef(pred_sp_v7, future[SETTLE] - future[CLEAR])[0, 1]:+.3f} "
              f"corr(pudzian)={np.corrcoef(p_pudzian, future[SETTLE] - future[CLEAR])[0, 1]:+.3f}")
        for name, caps, use_pudzian in [
            ("v7_meta_180", caps_180mw, False),
            ("pudzian_60", caps_60mw, True),
            ("pudzian_180", caps_180mw, True),
        ]:
            brief = {"products": future.index, "order_constraints": caps}
            if use_pudzian:
                orders = validate_orders(
                    brief,
                    build_pudzian_orders(brief, pred_da, edge_p, diag_p["util"].to_numpy(float), tail_p),
                )
            else:
                orders = build_v7_orders(
                    brief, pred_da, pred_sp_v7, pred_sp_v3, util,
                    pregate_sp24=pre["pregate_sp24"].to_numpy(dtype=float),
                    mode="el_primo_mega_turbo",
                )
            filled, stressed = _replay_fills(orders, future[CLEAR])
            sp_actual = future[SETTLE] - future[CLEAR]
            stressed_pnl = (stressed * sp_actual - 5 * stressed.abs()).sum()
            daily = (filled * sp_actual).resample("D").sum()
            months = daily.resample("MS").sum()
            hit = ((filled * sp_actual)[filled != 0] > 0).mean() * 100 if (filled != 0).any() else 0.0
            print(f"  {name:14} {daily.sum():11.0f} EUR  {filled.abs().sum():7.0f} MWh  "
                  f"hit {hit:4.1f}%  worst {daily.min():8.0f}  pos_d {(daily > 0).sum()}/{len(daily)}  "
                  f"pos_m {(months > 0).sum()}/{len(months)}  stressed {stressed_pnl:10.0f}")


def _fetch_live_commodities(client, base_commodities: pd.DataFrame) -> pd.DataFrame:
    """Overlay latest live gas, coal and CO2 curves onto historical prompt quotes."""
    merged = base_commodities.copy()
    for name in COMMODITIES:
        try:
            curve = client.get_commodity_curve(name)
        except Exception:
            continue
        rows = curve.get("rows") or []
        if not rows:
            continue
        series = pd.Series(
            {pd.Timestamp(row["delivery_date"], tz="UTC").normalize(): float(row["price"]) for row in rows}
        )
        merged = merged.reindex(merged.index.union(series.index).sort_values())
        merged.loc[series.index, name] = series
    return merged


def main():
    """Run offline replay from local archive (live API preview is disabled on branch 'tomek')."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["replay", "preview"])
    parser.add_argument("--archive", type=Path, default=None, help="Path to local extracted history directory")
    args = parser.parse_args()
    if args.mode == "preview":
        with connect() as client:
            summary = download_history(client, CACHE)
            dest = summary.destination
    else:
        if args.archive is not None:
            dest = args.archive
        else:
            candidates = sorted(p for p in CACHE.iterdir() if p.is_dir() and (p / "prices_hourly").exists()) if CACHE.exists() else []
            if not candidates:
                raise SystemExit(f"No local archive found under {CACHE}; pass --archive PATH.")
            dest = candidates[-1]
        history = indexed(pd.read_parquet(dest / "prices_hourly"))
        commodities = load_commodities(dest)
        revisions = load_revisions(dest)
        replay(history, commodities, revisions)


if __name__ == "__main__":
    main()
