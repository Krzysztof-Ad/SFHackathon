"""V4 auction strategy: Ridge-anchored DA + robust physical Spread ensemble + Bayesian/slope-aware laddering."""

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
from sklearn.linear_model import HuberRegressor, Ridge
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from sfhackathon import connect
from sf_hackathon_client import Order, download_history

CLEAR = "day_ahead_price_eur_mwh"
SETTLE = "realised_price_eur_mwh"
CACHE = Path.home() / ".cache" / "sfhackathon" / "history"
COMMODITIES = ("gas", "coal", "co2")

# Bayesian winner's-curse limit parameters (2024 OOS + 50-day live validated):
# E[Settle - p | DA = p, X] = S_hat + (beta - 1) * (p - DA_hat) >= m
BETA_EFF = 0.50  # Conservative shrinkage below empirical ~0.68 to guard against competitor crowding.
MARGIN = 4.0  # Required marginal expected edge in EUR/MWh.
REACH_CAP = 35.0  # Maximum limit reach away from predicted DA clearing price (EUR/MWh).
IMPACT_BETA = 0.50  # Assumed settlement self-impact as a multiple of DA self-impact for 60/180 MW ladders.
SPREAD_CLIP = 120.0  # Winsorization bound for robust spread training against extreme tail spikes.
MAX_LADDER_RUNGS = 10
MIN_ORDER_MW = 0.001  # 1 kW API volume resolution.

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
    """Decomposed DA (Ridge + HGB residual) and robust physical Spread (Huber + Ridge + HGB) model."""

    da_ridge: Pipeline
    da_hgb: HistGradientBoostingRegressor
    spread_huber: Pipeline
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
    """Compute strictly point-in-time DA anchors and PURE PHYSICAL forecast-error lags known at noon UTC gate.

    Excludes lagged settlement prices/spreads from the spread features so the spread model stays
    immune to competitor price distortion in live play.
    """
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


def build_feature_matrices(
    frame: pd.DataFrame,
    history_context: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build (X_da, X_spread) strictly gate-aligned feature matrices."""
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
    lags = _pit_physical_lags(idx, history_context if history_context is not None else frame)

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

    # 2. Day-ahead clearing price features (gas/coal/CO2 + clean thermal marginal costs + D-1 DA).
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
    """Fit the V4 FairValueModel (Ridge+HGB DA and Huber+Ridge+Winsorized-HGB physical Spread)."""
    clean = train.dropna(subset=[CLEAR, SETTLE]).sort_index()
    xd, xs = build_feature_matrices(clean, history_context=clean)
    y_da = clean[CLEAR].astype(float)
    y_sp = (clean[SETTLE].astype(float) - y_da)
    y_sp_clip = y_sp.clip(-SPREAD_CLIP, SPREAD_CLIP)

    da_ridge = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=50.0))
    da_ridge.fit(xd, y_da)
    da_hgb = HistGradientBoostingRegressor(
        max_iter=150, max_leaf_nodes=25, min_samples_leaf=40, l2_regularization=5.0,
        early_stopping=False, random_state=17,
    )
    da_hgb.fit(xd, y_da - da_ridge.predict(xd))

    spread_huber = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), HuberRegressor(alpha=300.0, max_iter=500))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        spread_huber.fit(xs, y_sp)
    spread_ridge = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=600.0))
    spread_ridge.fit(xs, y_sp_clip)
    spread_hgb = HistGradientBoostingRegressor(
        max_iter=180, max_leaf_nodes=18, min_samples_leaf=70, learning_rate=0.05, l2_regularization=10.0,
        early_stopping=False, random_state=17,
    )
    spread_hgb.fit(xs, y_sp_clip)

    return FairValueModel(
        da_ridge=da_ridge,
        da_hgb=da_hgb,
        spread_huber=spread_huber,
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
    """Return (pred_da, pred_spread, scarcity_util) in the row order of outlook."""
    xd, xs = build_feature_matrices(outlook, history_context=history_context)
    util = xs["util"].to_numpy(dtype=float)
    xd = xd.reindex(columns=model.da_columns)
    xs = xs.reindex(columns=model.spread_columns)
    pred_da = model.da_ridge.predict(xd) + model.da_hgb.predict(xd)
    pred_sp = (
        0.35 * model.spread_huber.predict(xs)
        + 0.30 * model.spread_ridge.predict(xs)
        + 0.35 * model.spread_hgb.predict(xs)
    )
    return pred_da, pred_sp, util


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


def build_bayesian_orders(
    brief: dict,
    pred_da: np.ndarray,
    pred_sp: np.ndarray,
    util: np.ndarray | None = None,
    *,
    cap_fraction: float = 1.0,
    beta_eff: float = BETA_EFF,
    margin: float = MARGIN,
    reach_cap: float = REACH_CAP,
) -> tuple[Order, ...]:
    """Build brief-driven Bayesian winner's-curse two-sided orders (1 row at 20 MW, slope-aware 10-rung ladder at 60/180 MW)."""
    caps = brief["order_constraints"]
    max_rows = min(int(caps["max_orders_per_side_per_product"]), MAX_LADDER_RUNGS)
    if max_rows <= 0:
        return ()
    buy_cap = max(0.0, float(caps["max_buy_mw_per_product"]) * cap_fraction)
    sell_cap = max(0.0, float(caps["max_sell_mw_per_product"]) * cap_fraction)
    buy_vols = _split_cap_mw(buy_cap, max_rows)
    sell_vols = _split_cap_mw(sell_cap, max_rows)
    denom = max(0.15, 1.0 - beta_eff)
    util_arr = np.full(len(pred_da), np.nan) if util is None else np.asarray(util, dtype=float)

    orders: list[Order] = []
    for delivery, c_hat, s_hat, u in zip(brief["products"], pred_da, pred_sp, util_arr, strict=True):
        if not (np.isfinite(c_hat) and np.isfinite(s_hat)):
            continue
        if max_rows == 1:
            bid = float(c_hat + np.clip((s_hat - margin) / denom, -reach_cap, reach_cap))
            ask = float(c_hat + np.clip((s_hat + margin) / denom, -reach_cap, reach_cap))
            if bid >= ask:
                mid = 0.5 * (bid + ask)
                bid, ask = mid - 0.5, mid + 0.5
            if buy_vols and buy_vols[0] >= MIN_ORDER_MW:
                orders.append(Order(delivery, "buy", bid, buy_vols[0]))
            if sell_vols and sell_vols[0] >= MIN_ORDER_MW:
                orders.append(Order(delivery, "sell", ask, sell_vols[0]))
        else:
            # Multi-row optimal slope-aware ladder around break-even price P_be:
            # k_opt = lambda_eff * (2 * (1 + IMPACT_BETA) / (1 - beta_eff) - 1)
            p_be = float(c_hat + np.clip(s_hat / denom, -reach_cap, reach_cap))
            lam = _regime_lambda(float(u))
            k_opt = lam * (2.0 * (1.0 + IMPACT_BETA) / denom - 1.0)
            base_hs = margin / denom
            cum_b = 0.0
            for vol in buy_vols:
                if vol >= MIN_ORDER_MW:
                    q_mid = cum_b + 0.5 * vol
                    price = p_be - base_hs - k_opt * q_mid
                    orders.append(Order(delivery, "buy", float(price), vol))
                    cum_b += vol
            cum_s = 0.0
            for vol in sell_vols:
                if vol >= MIN_ORDER_MW:
                    q_mid = cum_s + 0.5 * vol
                    price = p_be + base_hs + k_opt * q_mid
                    orders.append(Order(delivery, "sell", float(price), vol))
                    cum_s += vol
    return tuple(validate_orders(brief, orders))


def plan_orders(
    model: FairValueModel,
    brief: dict,
    commodities: pd.DataFrame | None = None,
    *,
    history_context: pd.DataFrame | None = None,
    revisions: pd.DataFrame | None = None,
    cap_fraction: float = 1.0,
) -> list[Order]:
    """Build the complete validated book from a fitted V4 FairValueModel, brief, commodities, context and revisions."""
    outlook = indexed(pd.DataFrame(brief["outlook"])).reindex(brief["products"])
    outlook = attach_commodities(outlook, commodities)
    outlook = attach_revisions(outlook, revisions)
    pred_da, pred_sp, util = predict_components(model, outlook, history_context=history_context)
    return list(build_bayesian_orders(brief, pred_da, pred_sp, util, cap_fraction=cap_fraction))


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
    """Replay archived gate outlooks with V4 FairValueModel and score hours with released outcomes."""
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
        pred_da, pred_sp, util = predict_components(model, future, history_context=labels)
        print(f"\n{start} to {end} exclusive | train={len(train)} scored={len(future)} | "
              f"DA_MAE={np.abs(future[CLEAR] - pred_da).mean():.2f} "
              f"corr(sp)={np.corrcoef(pred_sp, future[SETTLE] - future[CLEAR])[0, 1]:+.3f}")
        for name, caps in [("v4_1mw", caps_1mw), ("v4_20mw", caps_20mw), ("v4_ladder60", caps_60mw)]:
            brief = {"products": future.index, "order_constraints": caps}
            orders = build_bayesian_orders(brief, pred_da, pred_sp, util)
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
    print(f"Preview V4, round {current['id']}, deadline {current['submission_deadline']}, "
          f"{len(orders)} orders, caps={brief['order_constraints']}")
    for order in orders:
        print(f"{order.delivery_utc.isoformat()} {order.side:4} {order.volume_mw:g} MW "
              f"limit {order.price_eur_mwh:.4f} EUR/MWh")


if __name__ == "__main__":
    main()
