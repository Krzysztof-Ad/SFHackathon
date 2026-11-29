"""V3 auction strategy: Ridge-anchored DA model + stationary physical Spread ensemble with laddering."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from sfhackathon import connect
from sf_hackathon_client import Order, download_history

CLEAR = "day_ahead_price_eur_mwh"
SETTLE = "realised_price_eur_mwh"
CACHE = Path.home() / ".cache" / "sfhackathon" / "history"
COMMODITIES = ("gas", "coal", "co2")
BUFFER = 4.5  # EUR/MWh edge margin around predicted fair settlement (pred_da + pred_spread).
LADDER_SPAN = 30.5  # EUR/MWh additional spread across multi-row ladders (phases with >1 row/side).
LADDER_POWER = 1.35  # Concentrate ladder rungs closer to BUFFER while reserving tail capacity.
MAX_LADDER_RUNGS = 10
MIN_ORDER_MW = 0.001  # 1 kW API volume resolution.
# Optional per-cap ladder override read at every round; absent or invalid means the native V3 ladder.
LADDER_PROFILE_PATH = Path.home() / ".local" / "state" / "sfhackathon" / "live" / "ladder.json"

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


@dataclass(frozen=True)
class FairValueModel:
    """Decomposed day-ahead (Ridge + HGB residual) and stationary spread (Ridge + HGB) model."""

    da_ridge: Pipeline
    da_hgb: HistGradientBoostingRegressor
    spread_ridge: Pipeline
    spread_hgb: HistGradientBoostingRegressor
    da_columns: tuple[str, ...]
    spread_columns: tuple[str, ...]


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
    """Compute hourly forecast revisions (latest 1h run minus 9h and 17h pre-gate runs) from forecast rows.

    Accepts either the historical `forecasts` Parquet DataFrame or live `get_forecasts()["rows"]`.
    Strictly filters to runs issued at or before each delivery day's noon UTC gate.
    """
    df = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=list(REVISION_COLS))
    val_ts = pd.to_datetime(df["value_date_utc"], utc=True)
    crt_ts = pd.to_datetime(df["create_date_utc"], utc=True)
    gate = val_ts.dt.normalize() - pd.Timedelta(hours=12)
    hbg = (gate - crt_ts).dt.total_seconds() / 3600.0
    # Keep only point-in-time pre-gate runs and bucket to nominal 1h, 9h, 17h ages.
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
    # Average 15m intervals to hourly per (hour, tech, provider, age), then average across providers.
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
        # Handle occasional missing single provider by normalizing available weights per row.
        vals = providers.to_numpy(dtype=float)
        mask = np.isfinite(vals)
        num = np.where(mask, vals * w_vec, 0.0).sum(axis=1)
        den = np.where(mask, w_vec, 0.0).sum(axis=1)
        da_w = pd.Series(np.where(den > 0, num / np.where(den > 0, den, 1.0), np.nan), index=frame.index)
    else:
        da_w = eq_mean
    return da_w, eq_mean, providers


def _pit_lag_features(target_index: pd.DatetimeIndex, history: pd.DataFrame | None) -> pd.DataFrame:
    """Compute strictly point-in-time lagged market & realised-error features known at each day's noon UTC gate.

    For delivery day D (gate = D-1 12:00 UTC):
    - D-1 hours 00:00..11:00 UTC have ended by gate -> their spread & realised fundamental errors are known!
    - D-1 day-ahead prices (00:00..23:00) cleared on D-2 -> full D-1 DA price is known!
    - Completed days <= D-2 -> rolling 3-day and 7-day spreads & fundamental errors are known!
    """
    out = pd.DataFrame(index=target_index)
    lag_cols = [
        "dm1_da_mean", "dm1_da_same_h",
        "dm1_morn_spread", "dm1_late_spread", "dm1_morn_x_early",
        "dm2_day_spread", "roll3_spread", "roll7_spread", "same_h_lag",
        "dm1_morn_load_err", "dm1_morn_wind_err", "dm1_late_wind_err",
        "dm1_morn_solar_err", "dm1_morn_th_err",
        "roll7_load_err", "roll7_wind_err",
    ]
    if history is None or history.empty:
        for col in lag_cols:
            out[col] = np.nan
        return out

    h = history.sort_index()
    h = h[~h.index.duplicated(keep="last")]
    h_idx = h.index
    h_days = h_idx.normalize()
    h_hours = h_idx.hour

    da = pd.to_numeric(h[CLEAR], errors="coerce") if CLEAR in h else pd.Series(np.nan, index=h_idx)
    st = pd.to_numeric(h[SETTLE], errors="coerce") if SETTLE in h else pd.Series(np.nan, index=h_idx)
    sp = st - da

    da_day = da.groupby(h_days).mean()
    morn_mask = h_hours <= 11
    late_mask = (h_hours >= 8) & (h_hours <= 11)
    morn_sp = sp.loc[morn_mask].groupby(h_days[morn_mask]).mean()
    late_sp = sp.loc[late_mask].groupby(h_days[late_mask]).mean()
    full_sp = sp.groupby(h_days).mean()
    roll3_sp = full_sp.rolling(3, min_periods=1).mean()
    roll7_sp = full_sp.rolling(7, min_periods=2).mean()

    prev_day = target_index.normalize() - pd.Timedelta(days=1)
    prev2_day = target_index.normalize() - pd.Timedelta(days=2)
    t_hour = target_index.hour

    out["dm1_da_mean"] = da_day.reindex(prev_day).to_numpy(dtype=float)
    out["dm1_da_same_h"] = da.reindex(target_index - pd.Timedelta(hours=24)).to_numpy(dtype=float)
    out["dm1_morn_spread"] = morn_sp.reindex(prev_day).to_numpy(dtype=float)
    out["dm1_late_spread"] = late_sp.reindex(prev_day).to_numpy(dtype=float)
    out["dm1_morn_x_early"] = out["dm1_morn_spread"] * np.exp(-t_hour / 12.0)
    out["dm2_day_spread"] = full_sp.reindex(prev2_day).to_numpy(dtype=float)
    out["roll3_spread"] = roll3_sp.reindex(prev2_day).to_numpy(dtype=float)
    out["roll7_spread"] = roll7_sp.reindex(prev2_day).to_numpy(dtype=float)

    # Same-hour lagged spread: D-1 if hour <= 11 (ended by gate), else D-2.
    sh_d1 = sp.reindex(target_index - pd.Timedelta(hours=24)).to_numpy(dtype=float)
    sh_d2 = sp.reindex(target_index - pd.Timedelta(hours=48)).to_numpy(dtype=float)
    out["same_h_lag"] = np.where((t_hour <= 11) & np.isfinite(sh_d1), sh_d1, sh_d2)

    # Realised fundamental errors (actual - DA-weighted forecast) strictly up to gate.
    da_wind, _, _ = _da_weighted(h, "wind")
    da_solar, _, _ = _da_weighted(h, "solar")
    da_load, _, _ = _da_weighted(h, "load")
    th_ann = pd.to_numeric(h["thermal_announced_mw"], errors="coerce") if "thermal_announced_mw" in h else pd.Series(np.nan, index=h_idx)

    def _err_series(actual_col: str, fcast: pd.Series) -> pd.Series:
        if actual_col not in h:
            return pd.Series(np.nan, index=h_idx)
        return pd.to_numeric(h[actual_col], errors="coerce") - fcast

    l_err = _err_series("demand_mw", da_load)
    w_err = _err_series("wind_mw", da_wind)
    s_err = _err_series("solar_mw", da_solar)
    th_err = _err_series("thermal_available_mw", th_ann)

    out["dm1_morn_load_err"] = l_err.loc[morn_mask].groupby(h_days[morn_mask]).mean().reindex(prev_day).to_numpy(dtype=float)
    out["dm1_morn_wind_err"] = w_err.loc[morn_mask].groupby(h_days[morn_mask]).mean().reindex(prev_day).to_numpy(dtype=float)
    out["dm1_late_wind_err"] = w_err.loc[late_mask].groupby(h_days[late_mask]).mean().reindex(prev_day).to_numpy(dtype=float)
    out["dm1_morn_solar_err"] = s_err.loc[morn_mask].groupby(h_days[morn_mask]).mean().reindex(prev_day).to_numpy(dtype=float)
    out["dm1_morn_th_err"] = th_err.loc[morn_mask].groupby(h_days[morn_mask]).mean().reindex(prev_day).to_numpy(dtype=float)
    out["roll7_load_err"] = l_err.groupby(h_days).mean().rolling(7, min_periods=2).mean().reindex(prev2_day).to_numpy(dtype=float)
    out["roll7_wind_err"] = w_err.groupby(h_days).mean().rolling(7, min_periods=2).mean().reindex(prev2_day).to_numpy(dtype=float)
    return out


def build_feature_matrices(
    frame: pd.DataFrame,
    history_context: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build (X_da, X_spread) strictly gate-aligned feature matrices.

    - X_da includes gas, coal, CO2 and clean marginal-cost proxies plus D-1 DA anchors so the DA
      model extrapolates cleanly across fuel regimes.
    - X_spread excludes raw commodity price levels (avoiding fuel-level drift) and focuses on
      stationary physical imbalance drivers: exact DA weight mismatches, intra-day ramps, forecast
      revisions, pre-gate D-1 realised spreads/errors, utilization, and diurnal/seasonal cycles.
    """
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

    lags = _pit_lag_features(idx, history_context if history_context is not None else frame)

    # 1. Stationary physical spread features (NO raw gas/coal/CO2 levels).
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

    # Intra-day ramps (strictly known within each 24h brief; drives hidden thermal ramp derating).
    xs["da_res_ramp_1h"] = da_res.groupby(day_key).diff().fillna(0.0)
    xs["pos_res_ramp_1h"] = xs["da_res_ramp_1h"].clip(lower=0.0)
    xs["da_res_ramp_next"] = da_res.groupby(day_key).shift(-1).sub(da_res).fillna(0.0)
    xs["load_ramp_1h"] = da_load.groupby(day_key).diff().fillna(0.0)
    xs["solar_ramp_1h"] = da_solar.groupby(day_key).diff().fillna(0.0)
    xs["wind_ramp_1h"] = da_wind.groupby(day_key).diff().fillna(0.0)

    # Forecast revisions (1h - 9h and 1h - 17h before gate).
    for col in REVISION_COLS:
        xs[col] = frame[col].astype(float) if col in frame else np.nan

    # Calendar + hour one-hots for Ridge diurnal bias.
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
    for h_val in range(24):
        xs[f"h_{h_val}"] = (hour == h_val).astype(float)

    for col in lags.columns:
        if not col.startswith("dm1_da_"):
            xs[col] = lags[col]

    # 2. Day-ahead clearing price features (with gas/coal/CO2 + clean thermal marginal costs + D-1 DA).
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


def fit_settlement(train: pd.DataFrame) -> FairValueModel:
    """Fit the decomposed V3 FairValueModel (Ridge-anchored DA + Ridge/HGB Spread) with equal weights."""
    clean = train.dropna(subset=[CLEAR, SETTLE]).sort_index()
    xd, xs = build_feature_matrices(clean, history_context=clean)
    y_da = clean[CLEAR].astype(float)
    y_sp = (clean[SETTLE].astype(float) - y_da)

    da_ridge = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=50.0))
    da_ridge.fit(xd, y_da)
    da_resid = y_da - da_ridge.predict(xd)
    da_hgb = HistGradientBoostingRegressor(
        max_iter=150, max_leaf_nodes=25, min_samples_leaf=40, l2_regularization=5.0,
        early_stopping=False, random_state=17,
    )
    da_hgb.fit(xd, da_resid)

    spread_ridge = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=500.0))
    spread_ridge.fit(xs, y_sp)
    spread_hgb = HistGradientBoostingRegressor(
        max_iter=150, max_leaf_nodes=20, min_samples_leaf=60, l2_regularization=10.0,
        early_stopping=False, random_state=17,
    )
    spread_hgb.fit(xs, y_sp)

    return FairValueModel(
        da_ridge=da_ridge,
        da_hgb=da_hgb,
        spread_ridge=spread_ridge,
        spread_hgb=spread_hgb,
        da_columns=tuple(xd.columns),
        spread_columns=tuple(xs.columns),
    )


def predict_components(
    model: FairValueModel,
    outlook: pd.DataFrame,
    history_context: pd.DataFrame | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (pred_da, pred_spread, fair_settlement) in EUR/MWh in the row order of outlook."""
    xd, xs = build_feature_matrices(outlook, history_context=history_context)
    xd = xd.reindex(columns=model.da_columns)
    xs = xs.reindex(columns=model.spread_columns)
    pred_da = model.da_ridge.predict(xd) + model.da_hgb.predict(xd)
    pred_sp = 0.5 * model.spread_ridge.predict(xs) + 0.5 * model.spread_hgb.predict(xs)
    return pred_da, pred_sp, pred_da + pred_sp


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


def _ladder_offsets(n_rungs: int, buffer: float = BUFFER, span: float = LADDER_SPAN) -> np.ndarray:
    """Return monotonically increasing EUR/MWh offsets from predicted fair settlement for n_rungs."""
    if n_rungs <= 1:
        return np.array([buffer], dtype=float)
    grid = np.linspace(0.0, 1.0, n_rungs) ** LADDER_POWER
    return buffer + span * grid


def _split_cap_mw(cap_mw: float, n_rungs: int) -> list[float]:
    """Split a side's MW cap across n_rungs in exact kW increments so the sum never exceeds cap_mw."""
    total_kw = int(math.floor(cap_mw * 1000.0 + 1e-9))
    if total_kw <= 0 or n_rungs <= 0:
        return []
    n_rungs = min(n_rungs, total_kw)
    base, extra = divmod(total_kw, n_rungs)
    return [(base + (1 if i < extra else 0)) / 1000.0 for i in range(n_rungs)]


def _profile_side(entry: dict, side: str, max_rows: int) -> tuple[np.ndarray, np.ndarray] | None:
    """Return validated (offsets, weights) arrays for one side of a profile entry, or None if malformed."""
    offsets = np.asarray(entry[f"{side}_offsets"], dtype=float)
    weights = np.asarray(entry[f"{side}_weights"], dtype=float)
    if (offsets.ndim != 1 or offsets.shape != weights.shape or not 1 <= len(offsets) <= max_rows
            or not np.isfinite(offsets).all() or not np.isfinite(weights).all()
            or offsets.min() <= 0.0 or weights.min() < 0.0 or weights.sum() <= 0.0):
        return None
    return offsets, weights


def load_ladder_profile(caps: dict, path: Path | None = None) -> dict | None:
    """Return the ladder override for this round's per-side MW cap, or None for the native V3 ladder.

    The JSON file maps a cap such as "180" (or "default") to an entry with buy_offsets, sell_offsets
    (EUR/MWh from the center, positive), buy_weights, sell_weights (relative MW shares of the side cap),
    and optionally center_shift (EUR/MWh), hour_overrides (a list of {"hours": [UTC hours], plus either
    side's offsets and weights}), net_lean_c (EUR/MWh added to every center per unit of yesterday's mean
    net position as a fraction of the cap), shape_b and shape_clip (center moves by clip(-shape_b * (fair - the day's
    mean fair), +-shape_clip)) and tilt ({"k", "clip", "intercept", "features": {name: [mu, sd, beta]}},
    a linear spread forecast added to the center, see spread_tilt). A missing, unreadable or malformed
    file returns None, so the writer falls back to the native ladder.
    """
    try:
        raw = json.loads((path or LADDER_PROFILE_PATH).read_text())
        max_rows = min(int(caps["max_orders_per_side_per_product"]), MAX_LADDER_RUNGS)
        cap_key = str(int(round(float(caps["max_buy_mw_per_product"]))))
        entry = raw.get(cap_key, raw.get("default"))
        if not isinstance(entry, dict) or max_rows <= 0:
            return None
        base = {side: _profile_side(entry, side, max_rows) for side in ("buy", "sell")}
        shift = float(entry.get("center_shift", 0.0))
        if base["buy"] is None or base["sell"] is None or not abs(shift) <= 60.0:
            return None
        by_hour = {hour: dict(base) for hour in range(24)}
        for override in entry.get("hour_overrides", []):
            for side in ("buy", "sell"):
                if f"{side}_offsets" in override:
                    rungs = _profile_side(override, side, max_rows)
                    if rungs is None:
                        return None
                    for hour in override["hours"]:
                        by_hour[int(hour)][side] = rungs
        tilt = entry.get("tilt")
        if tilt is not None:
            day = tilt.get("day")
            tilt = {
                "k": float(tilt["k"]), "clip": float(tilt["clip"]), "intercept": float(tilt["intercept"]),
                "features": {str(name): tuple(float(v) for v in row) for name, row in tilt["features"].items()},
            }
            rows = list(tilt["features"].values())
            numbers = [tilt["k"], tilt["clip"], tilt["intercept"]]
            if day is not None:
                tilt["day"] = {
                    "intercept": float(day["intercept"]), "weight": min(1.0, max(0.0, float(day.get("weight", 1.0)))),
                    "features": {str(name): tuple(float(v) for v in row) for name, row in day["features"].items()},
                }
                rows += list(tilt["day"]["features"].values())
                numbers.append(tilt["day"]["intercept"])
            numbers += [v for row in rows for v in row]
            if (not np.isfinite(numbers).all() or not 0.0 <= tilt["k"] <= 3.0 or not 0.0 <= tilt["clip"] <= 60.0
                    or any(len(row) != 3 or row[1] <= 0.0 for row in rows)):
                return None
        shape_b, shape_clip = float(entry.get("shape_b", 0.0)), float(entry.get("shape_clip", 10.0))
        net_lean_c = float(entry.get("net_lean_c", 0.0))
        if not (0.0 <= shape_b <= 0.5 and 0.0 <= shape_clip <= 30.0 and 0.0 <= net_lean_c <= 15.0):
            return None
        return {"center_shift": shift, "by_hour": by_hour, "tilt": tilt, "shape_b": shape_b, "shape_clip": shape_clip,
                "net_lean_c": net_lean_c}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


TILT_BASE_FEATURES = tuple(f"d{tag}{i}" for i in range(4) for tag in "LWS") + ("wlev", "slev", "util")
TILT_BLOCKS = (("n", 0, 7), ("m", 8, 15), ("e", 16, 23))  # UTC hour blocks of the day-level forecast


def _linear(features: dict, values: dict, intercept: float):
    """Return intercept + sum(beta * (value - mu) / sd) over the stored (mu, sd, beta) rows."""
    total = intercept
    for name, (mu, sd, beta) in features.items():
        total = total + beta * (values[name] - mu) / sd
    return total


def spread_tilt(outlook: pd.DataFrame, tilt: dict | None) -> np.ndarray:
    """Return the per-hour center shift k * clip(S_hat) in EUR/MWh, in the row order of outlook.

    S_hat forecasts settlement minus clearing from gate forecasts only. The hourly model is linear in each
    forecaster's deviation from the auction's forecast mix (dL0..3 load vs the equal mean, dW0..3 and
    dS0..3 vs the DA-weighted wind and solar), wlev/slev (mix over installed MW), util (residual load over
    announced thermal MW) and UTC hour dummies h0..h23. With tilt["day"], the level comes from a day
    model instead: the same 15 physical features averaged over the whole outlook (suffix _d) and over UTC
    hours 00-07, 08-15, 16-23 (_n, _m, _e), R_d (mean residual-load forecast / 1e4), dRsum_d (mean summed
    disagreement) and weekday dummies dow_0..6. The day model replaces the hourly model's own mean with
    weight tilt["day"]["weight"] (1 = fully, 0 = not at all); the hourly deviations are kept. The outlook must hold one delivery day. Missing inputs count as zero and any failure
    returns a zero shift.
    """
    zero = np.zeros(len(outlook))
    if not tilt:
        return zero
    try:
        feats = pd.DataFrame(index=outlook.index)
        mixes = {}
        for tech, tag, weights in (("load", "L", None), ("wind", "W", DA_WEIGHTS["wind"]),
                                   ("solar", "S", DA_WEIGHTS["solar"])):
            cols = [f"{tech}_forecaster_{i}" for i in range(1, 5)]
            values = outlook[cols].astype(float).to_numpy()
            mix = values.mean(axis=1) if weights is None else values @ np.array([weights[c] for c in cols])
            mixes[tag] = mix
            for i in range(4):
                feats[f"d{tag}{i}"] = values[:, i] - mix
        residual_load = mixes["L"] - mixes["W"] - mixes["S"]
        feats["wlev"] = mixes["W"] / outlook["wind_installed_mw"].astype(float).to_numpy()
        feats["slev"] = mixes["S"] / outlook["solar_installed_mw"].astype(float).to_numpy()
        feats["util"] = residual_load / outlook["thermal_announced_mw"].astype(float).to_numpy()
        index = pd.DatetimeIndex(outlook.index)
        hour = index.hour
        for h in range(24):
            feats[f"h{h}"] = (hour == h).astype(float)
        feats = feats.replace([np.inf, -np.inf], np.nan).fillna(0.0)
        s_hat = _linear(tilt["features"], {name: feats[name].to_numpy() for name in tilt["features"]},
                        np.full(len(outlook), tilt["intercept"]))
        day = tilt.get("day")
        if day:
            base = feats[list(TILT_BASE_FEATURES)]
            values = {f"{name}_d": float(base[name].mean()) for name in base}
            for suffix, first, last in TILT_BLOCKS:
                block = base[(hour >= first) & (hour <= last)]
                for name in base:
                    values[f"{name}_{suffix}"] = float(block[name].mean()) if len(block) else 0.0
            finite = residual_load[np.isfinite(residual_load)]
            values["R_d"] = float(finite.mean()) / 1e4 if len(finite) else 0.0
            disagreement = (base[[f"dL{i}" for i in range(4)]].sum(axis=1) - base[[f"dW{i}" for i in range(4)]].sum(axis=1)
                            - base[[f"dS{i}" for i in range(4)]].sum(axis=1))
            values["dRsum_d"] = float(disagreement.mean())
            weekday = index[0].dayofweek
            for d in range(7):
                values[f"dow_{d}"] = 1.0 if weekday == d else 0.0
            s_hat = s_hat + day.get("weight", 1.0) * (_linear(day["features"], values, day["intercept"]) - s_hat.mean())
        shift = tilt["k"] * np.clip(s_hat, -tilt["clip"], tilt["clip"])
        return shift if np.isfinite(shift).all() else zero
    except (KeyError, ValueError, TypeError, IndexError):
        return zero


def _split_weighted_mw(cap_mw: float, weights: np.ndarray) -> list[float]:
    """Split a side's MW cap by relative weights in whole kW; the sum never exceeds cap_mw."""
    total_kw = int(math.floor(cap_mw * 1000.0 + 1e-9))
    if total_kw <= 0:
        return [0.0] * len(weights)
    share = weights / weights.sum()
    alloc = np.floor(total_kw * share + 1e-9).astype(int)
    # Hand the rounding remainder to the heaviest rungs, one kW each.
    for i in np.argsort(-share)[: max(0, total_kw - int(alloc.sum()))]:
        alloc[i] += 1
    return [kw / 1000.0 for kw in alloc]


def build_ladder_orders(
    brief: dict,
    fair_values: np.ndarray,
    *,
    cap_fraction: float = 1.0,
    buffer: float = BUFFER,
    profile: dict | None = None,
    tilt_shift: np.ndarray | None = None,
) -> tuple[Order, ...]:
    """Build brief-driven two-sided limit orders (single row or 10-rung elastic ladder).

    With a profile from load_ladder_profile, each side and UTC delivery hour uses its own offsets and MW
    weights around the V3 center plus center_shift plus tilt_shift (EUR/MWh per product, see spread_tilt).
    Without a profile the book is the native equal-MW V3 ladder.
    """
    caps = brief["order_constraints"]
    max_rows = min(int(caps["max_orders_per_side_per_product"]), MAX_LADDER_RUNGS)
    if max_rows <= 0:
        return ()
    buy_cap = max(0.0, float(caps["max_buy_mw_per_product"]) * cap_fraction)
    sell_cap = max(0.0, float(caps["max_sell_mw_per_product"]) * cap_fraction)
    orders: list[Order] = []
    if profile is None:
        offsets = _ladder_offsets(max_rows, buffer=buffer)
        buy_vols = _split_cap_mw(buy_cap, len(offsets))
        sell_vols = _split_cap_mw(sell_cap, len(offsets))
        for delivery, fair in zip(brief["products"], fair_values, strict=True):
            if not np.isfinite(fair):
                continue
            for offset, vol in zip(offsets, buy_vols):
                if vol >= MIN_ORDER_MW:
                    orders.append(Order(delivery, "buy", float(fair - offset), vol))
            for offset, vol in zip(offsets, sell_vols):
                if vol >= MIN_ORDER_MW:
                    orders.append(Order(delivery, "sell", float(fair + offset), vol))
        return tuple(validate_orders(brief, orders))

    shifts = np.zeros(len(fair_values)) if tilt_shift is None else np.asarray(tilt_shift, dtype=float)
    for delivery, fair, shift in zip(brief["products"], fair_values, shifts, strict=True):
        center = fair + profile["center_shift"] + shift
        if not np.isfinite(center):
            continue
        rungs = profile["by_hour"][pd.Timestamp(delivery).tz_convert("UTC").hour]
        for side, sign, cap in (("buy", -1.0, buy_cap), ("sell", 1.0, sell_cap)):
            offsets, weights = rungs[side]
            for offset, vol in zip(offsets, _split_weighted_mw(cap, weights)):
                if vol >= MIN_ORDER_MW:
                    orders.append(Order(delivery, side, float(center + sign * offset), vol))
    return tuple(validate_orders(brief, orders))


def plan_orders(
    model: FairValueModel,
    brief: dict,
    commodities: pd.DataFrame | None = None,
    *,
    history_context: pd.DataFrame | None = None,
    revisions: pd.DataFrame | None = None,
    cap_fraction: float = 1.0,
    prev_net_mw: float | None = None,
) -> list[Order]:
    """Build the complete validated book from a fitted FairValueModel, brief, commodities, context and revisions.

    prev_net_mw is our mean net filled MW per hour on the previous delivery day (buys positive), or None
    when unknown; only a ladder profile with net_lean_c uses it.
    """
    outlook = indexed(pd.DataFrame(brief["outlook"])).reindex(brief["products"])
    outlook = attach_commodities(outlook, commodities)
    outlook = attach_revisions(outlook, revisions)
    _, _, fair = predict_components(model, outlook, history_context=history_context)
    try:
        profile = load_ladder_profile(brief["order_constraints"])
    except Exception:  # noqa: BLE001 - a hand-edited profile must never stop the writer
        profile = None
    if profile is not None:
        try:
            tilt_shift = spread_tilt(outlook, profile["tilt"])
            if profile["shape_b"] > 0.0:
                # V3 overstates the intraday price profile: pull each hour's center toward the day's mean fair.
                tilt_shift = tilt_shift + np.clip(-profile["shape_b"] * (fair - np.nanmean(fair)),
                                                  -profile["shape_clip"], profile["shape_clip"])
            if profile["net_lean_c"] > 0.0 and prev_net_mw is not None and np.isfinite(prev_net_mw):
                # Yesterday's position tends to pay again today: lean the whole day's centers the same way.
                cap = max(1e-9, float(brief["order_constraints"]["max_buy_mw_per_product"]))
                tilt_shift = tilt_shift + profile["net_lean_c"] * float(np.clip(prev_net_mw / cap, -1.0, 1.0))
            orders = build_ladder_orders(brief, fair, cap_fraction=cap_fraction, profile=profile, tilt_shift=tilt_shift)
            if orders:
                return list(orders)
        except Exception:  # noqa: BLE001 - any profile fault must fall back to the native book, never skip a round
            pass
    return list(build_ladder_orders(brief, fair, cap_fraction=cap_fraction))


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
    """Replay archived gate outlooks with V3 FairValueModel and score hours with released outcomes."""
    full = attach_revisions(attach_commodities(history, commodities), revisions)
    caps_1mw = dict(price_floor_eur_mwh=-500., price_cap_eur_mwh=1200., max_orders_per_side_per_product=1,
                    max_buy_mw_per_product=1., max_sell_mw_per_product=1.)
    caps_20mw = dict(price_floor_eur_mwh=-500., price_cap_eur_mwh=1200., max_orders_per_side_per_product=1,
                     max_buy_mw_per_product=20., max_sell_mw_per_product=20.)
    caps_60mw = dict(price_floor_eur_mwh=-500., price_cap_eur_mwh=1200., max_orders_per_side_per_product=10,
                     max_buy_mw_per_product=60., max_sell_mw_per_product=60.)
    labels = full.dropna(subset=[CLEAR, SETTLE])
    for start, end in [("2024-01-01", "2024-07-01"), ("2024-07-01", "2025-01-01")]:
        future = labels.loc[(labels.index >= start) & (labels.index < end)]
        gate = pd.Timestamp(start, tz="UTC") - pd.Timedelta(hours=12)
        train = labels.loc[labels.index + pd.Timedelta(hours=1) <= gate]
        model = fit_settlement(train)
        pred_da, pred_sp, fair = predict_components(model, future, history_context=labels)
        print(f"\n{start} to {end} exclusive | train={len(train)} scored={len(future)} | "
              f"DA_MAE={np.abs(future[CLEAR] - pred_da).mean():.2f} "
              f"corr(sp)={np.corrcoef(pred_sp, future[SETTLE] - future[CLEAR])[0, 1]:+.3f}")
        for name, caps in [("v3_1mw", caps_1mw), ("v3_20mw", caps_20mw), ("v3_ladder60", caps_60mw)]:
            brief = {"products": future.index, "order_constraints": caps}
            orders = build_ladder_orders(brief, fair)
            filled, stressed = _replay_fills(orders, future[CLEAR])
            sp_actual = future[SETTLE] - future[CLEAR]
            stressed_pnl = (stressed * sp_actual - 5 * stressed.abs()).sum()
            daily = (filled * sp_actual).resample("D").sum()
            months = daily.resample("MS").sum()
            hit = ((filled * sp_actual)[filled != 0] > 0).mean() * 100 if (filled != 0).any() else 0.0
            print(f"  {name:12} {daily.sum():11.0f} EUR  {filled.abs().sum():7.0f} MWh  "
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
    """Replay the verified archive or print a read-only candidate book for the open round."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["replay", "preview"])
    args = parser.parse_args()
    with connect() as client:
        summary = download_history(client, CACHE)
        history = indexed(pd.read_parquet(summary.destination / "prices_hourly"))
        commodities = load_commodities(summary.destination)
        revisions = load_revisions(summary.destination)
        if args.mode == "replay":
            replay(history, commodities, revisions)
            return
        status = client.get_game_status()
        current = status.get("current_round")
        if not current or current["state"] != "open" or str(status["game"]["id"]) != str(summary.game_id):
            raise SystemExit("No open round for this archive")
        brief = client.get_round_brief(current["id"])
        commodities = _fetch_live_commodities(client, commodities)
        d = brief["delivery_day"]
        try:
            fcast = client.get_forecasts(delivery_from=d, delivery_to=d + pd.Timedelta(days=1))
            live_rev = compute_revisions_from_rows(fcast.get("rows") or [])
        except Exception:
            live_rev = None
    train = attach_revisions(
        attach_commodities(
            history.loc[history.index + pd.Timedelta(hours=1) <= brief["simulated_gate_at"]].dropna(subset=[CLEAR, SETTLE]),
            commodities,
        ),
        revisions,
    )
    model = fit_settlement(train)
    orders = plan_orders(model, brief, commodities, history_context=train, revisions=live_rev)
    print(f"Preview V3, round {current['id']}, deadline {current['submission_deadline']}, "
          f"{len(orders)} orders, caps={brief['order_constraints']}")
    for order in orders:
        print(f"{order.delivery_utc.isoformat()} {order.side:4} {order.volume_mw:g} MW "
              f"limit {order.price_eur_mwh:.4f} EUR/MWh")


if __name__ == "__main__":
    main()
