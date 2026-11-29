"""Pudzian 180 MW Orthogonal Bazooka ("Tanio Skóry Nie Sprzedamy!").

High-EV, right-convexity Phase 4 (180 MW) tournament comeback strategy built on branch 'tomek':
1. Uncrowded Orthogonal Nonlinear Physics (`P_pudzian`):
   - Full-history decomposed physical forecast-error models (`load_err`, `wind_err`, `solar_err`,
     `th_gap` -> `0.0178*(L - W - S) - 0.0095*T`), combining:
     * Nonlinear wind capacity-factor inverted parabola & per-provider CF^2 curves
     * Nonlinear solar capacity-factor high-sun flip (`s_cf > 0.48`) & capacity scaling + solar glut
     * Deterministic 12-month seasonal load wave (`sin/cos(doy)` x `load_f1..4`)
     * Pre-gate forecast revisions (`-9h -> -1h` & `-17h -> -9h` + daily means)
     * Merit-order nonlinear scarcity kinks, intraday ramps & announced thermal jumps
     * Strictly PIT pre-gate morning physical errors (`D-1 <= 10:00 UTC`) & 3/7/14/30d physical lags
   - Blends clean orthogonal features (50%) with full physical context (50%) using Ridge + regHGB.
2. Two-Part Market Equilibrium (`E_hat = P_pudzian + g_pub * S_pub + 0.85 * R_dev + 0.30 * clip(R_lvl, +-12)`):
   - Fits a dedicated proxy `S_pub` of the crowded public linear signal (`s_hat_coef` features).
   - Tracks `resid = spread - (0.0178*eR - 0.0095*eT)` strictly PIT (`days <= D-2`) online:
     * `g_pub` (hl=14d ridge-shrunk slope of `resid` on `S_pub`): automatically learns and subtracts
       rivals' 180 MW over-crowding of public signals while preserving 100% of orthogonal physics!
     * `R_dev` (hl=7d EWMA within-day residual after removing `g_pub * S_pub`): adapts rapidly to
       winter->spring solar shifts and sudden rival refits.
     * `R_lvl` (hl=6d EWMA daily-level residual): captures multi-day macro crowd bias.
3. Tail-Hunting Convex Optimal-Impact Sizing:
   - Almgren-Chriss / tournament-convex formula:
       `q*(h) = clip(sign(E_h) * M_tail(h) * max(0, |E_h| - tau)^p / (2 * s * (FB + lambda_DA(u_h))), -cap, +cap)`
   - Deadzone `tau = 3.5 EUR/MWh` -> strictly 0 MW on flat noise hours (zero self-impact bleed).
   - Tail multiplier `M_tail in [1.0, 1.85]` boosts size to full +-180 MW when Same-Sign Pre-Gate
     Morning (`D-1 00-10 UTC`), High Weather/Revision Volatility, and Day-Wide Conviction align.
4. Zero-Adverse-Selection Execution (100% Marketable Directional Entry):
   - Enters 100% of `|q*(h)|` via a single marketable directional order (`DA_hat +- 65 EUR/MWh`)
     on the favoured side, with **0 MW on the opposite side** (eliminating 180 MW passive adverse
     selection where `clearing < fair - 25` averaged -62 EUR/MWh!).
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from sf_hackathon_client import Order

CLEAR = "day_ahead_price_eur_mwh"
SETTLE = "realised_price_eur_mwh"

B_R = 0.0178
B_T = -0.0095
FB = 0.01843
W_DA = np.array([0.665, 0.212, 0.053, 0.070], dtype=float)
S_DA = np.array([0.368, 0.070, 0.374, 0.188], dtype=float)

# Pudzian 180 MW Orthogonal Bazooka hyperparameters (Stage 2B verified across all 4 suites)
PUDZIAN_S = 0.82
PUDZIAN_TAU = 3.5
PUDZIAN_POWER = 1.15
PUDZIAN_MKT_OFFSET = 65.0
PUDZIAN_HL_DEV = 7.0
PUDZIAN_HL_LVL = 6.0
PUDZIAN_HL_REG = 14.0
PUDZIAN_REG_PRIOR = 2500.0
PUDZIAN_W_DEV = 0.85
PUDZIAN_W_LVL = 0.30
PUDZIAN_LVL_CLIP = 12.0
MIN_ORDER_MW = 0.001

PHYS_ERR_SPECS = (
    ("load_err", 0.75),
    ("wind_err", 0.72),
    ("solar_err", 0.50),
    ("th_gap", 0.50),
)


@dataclass(frozen=True)
class PudzianBazookaModel:
    """Fitted Pudzian 180 MW Orthogonal Bazooka model bundle."""

    pub_model: Pipeline
    clean_models: dict[str, tuple[Pipeline, HistGradientBoostingRegressor, float]]
    super_models: dict[str, tuple[Pipeline, HistGradientBoostingRegressor, float]]
    pub_columns: tuple[str, ...]
    clean_columns: tuple[str, ...]
    super_columns: tuple[str, ...]


def regime_lambda_vec(util: np.ndarray) -> np.ndarray:
    """Empirical DA auction curve slope lambda_DA(util) in EUR/MWh/MW."""
    u = np.asarray(util, dtype=float)
    lam = np.full_like(u, 0.0085, dtype=float)
    lam = np.where(u < 0.16, 0.0135, lam)
    lam = np.where((u >= 0.16) & (u < 0.36), 0.0050, lam)
    lam = np.where((u >= 0.36) & (u < 0.48), 0.0095, lam)
    lam = np.where(u >= 0.48, 0.0145, lam)
    return np.where(np.isfinite(u), lam, 0.0085)


def _safe_series(frame: pd.DataFrame, col: str, default: float = np.nan) -> pd.Series:
    if col in frame.columns:
        return pd.to_numeric(frame[col], errors="coerce")
    return pd.Series(default, index=frame.index, dtype=float)


def _da_mix(frame: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.Series]:
    lf = np.column_stack([_safe_series(frame, f"load_forecaster_{i}").to_numpy(float) for i in range(1, 5)])
    wf = np.column_stack([_safe_series(frame, f"wind_forecaster_{i}").to_numpy(float) for i in range(1, 5)])
    sf = np.column_stack([_safe_series(frame, f"solar_forecaster_{i}").to_numpy(float) for i in range(1, 5)])
    da_l = pd.Series(np.nanmean(lf, axis=1), index=frame.index)
    w_mask = np.isfinite(wf)
    w_den = np.where(w_mask, W_DA, 0.0).sum(axis=1)
    da_w = pd.Series(np.where(w_den > 0, np.where(w_mask, wf * W_DA, 0.0).sum(axis=1) / np.where(w_den > 0, w_den, 1.0), np.nan), index=frame.index)
    s_mask = np.isfinite(sf)
    s_den = np.where(s_mask, S_DA, 0.0).sum(axis=1)
    da_s = pd.Series(np.where(s_den > 0, np.where(s_mask, sf * S_DA, 0.0).sum(axis=1) / np.where(s_den > 0, s_den, 1.0), np.nan), index=frame.index)
    return da_l, da_w, da_s


def build_public_linear_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Exact feature set of the crowded public linear s_hat_coef.csv model."""
    idx = frame.index
    da_l, da_w, da_s = _da_mix(frame)
    w_cap = np.clip(_safe_series(frame, "wind_installed_mw", 15000.0).to_numpy(float), 1.0, None)
    s_cap = np.clip(_safe_series(frame, "solar_installed_mw", 15000.0).to_numpy(float), 1.0, None)
    th = np.clip(_safe_series(frame, "thermal_announced_mw", 25000.0).to_numpy(float), 1.0, None)
    X = pd.DataFrame(index=idx)
    for i in range(1, 5):
        X[f"dL{i-1}"] = _safe_series(frame, f"load_forecaster_{i}") - da_l
        X[f"dW{i-1}"] = _safe_series(frame, f"wind_forecaster_{i}") - da_w
        X[f"dS{i-1}"] = _safe_series(frame, f"solar_forecaster_{i}") - da_s
    X["wlev"] = da_w.to_numpy(float) / w_cap
    X["slev"] = da_s.to_numpy(float) / s_cap
    X["util"] = (da_l - da_w - da_s).to_numpy(float) / th
    for h in range(24):
        X[f"h{h}"] = (idx.hour == h).astype(float)
    return X.replace([np.inf, -np.inf], np.nan).fillna(0.0)


def _pit_history_stats(target_idx: pd.DatetimeIndex, history: pd.DataFrame | None) -> pd.DataFrame:
    """Strictly PIT pre-gate realized physical errors & morning spread (hours finishing <= D-1 11:00 UTC)."""
    out = pd.DataFrame(index=target_idx)
    cols = [
        "dm1_morn_rl", "dm1_morn_th", "dm1_morn_l", "dm1_morn_w", "dm1_morn_s", "dm1_morn_sp",
        "r3_rl", "r7_rl", "r14_rl", "r30_rl",
        "r3_th", "r7_th", "r14_th", "r30_th",
        "r3_l", "r7_l", "r14_l", "r30_l",
        "r3_w", "r7_w", "r14_w", "r30_w",
        "r3_s", "r7_s", "r14_s", "r30_s",
    ]
    if history is None or history.empty:
        for c in cols:
            out[c] = np.nan
        return out

    h = history.sort_index()
    h = h[~h.index.duplicated(keep="last")]
    da_l, da_w, da_s = _da_mix(h)
    th_ann = _safe_series(h, "thermal_announced_mw")
    l_err = _safe_series(h, "demand_mw") - da_l
    w_err = _safe_series(h, "wind_mw") - da_w
    s_err = _safe_series(h, "solar_mw") - da_s
    t_err = _safe_series(h, "thermal_available_mw") - th_ann
    rl_err = l_err - w_err - s_err
    sp = (_safe_series(h, SETTLE) - _safe_series(h, CLEAR)).clip(-140.0, 140.0)

    h_days = h.index.normalize()
    morn = h.index.hour <= 10  # delivery <= D-1 10:00 UTC => finished by D-1 11:00 UTC (1h before gate)
    t_days = target_idx.normalize()
    prev1 = t_days - pd.Timedelta(days=1)
    prev2 = t_days - pd.Timedelta(days=2)

    for nm, ser in (("rl", rl_err), ("th", t_err), ("l", l_err), ("w", w_err), ("s", s_err), ("sp", sp)):
        m_ser = ser.loc[morn].groupby(h_days[morn]).mean()
        out[f"dm1_morn_{nm}"] = m_ser.reindex(prev1).to_numpy(float)
        if nm != "sp":
            d_ser = ser.groupby(h_days).mean()
            for w in (3, 7, 14, 30):
                out[f"r{w}_{nm}"] = d_ser.rolling(w, min_periods=max(1, w // 3)).mean().reindex(prev2).to_numpy(float)
    return out


def build_pudzian_features(
    frame: pd.DataFrame,
    history_context: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Build (X_pub, X_clean_orth, X_super_phys, meta_diag) strictly gate-visible feature frames."""
    idx = frame.index
    day = idx.normalize()
    hr = idx.hour.to_numpy(float)
    doy = idx.dayofyear.to_numpy(float)
    s_doy, c_doy = np.sin(2 * np.pi * doy / 365.25), np.cos(2 * np.pi * doy / 365.25)
    s2_doy, c2_doy = np.sin(4 * np.pi * doy / 365.25), np.cos(4 * np.pi * doy / 365.25)
    s_hr, c_hr = np.sin(2 * np.pi * hr / 24.0), np.cos(2 * np.pi * hr / 24.0)

    da_l, da_w, da_s = _da_mix(frame)
    da_res = da_l - da_w - da_s
    w_cap = np.clip(_safe_series(frame, "wind_installed_mw", 15000.0).to_numpy(float), 1.0, None)
    s_cap = np.clip(_safe_series(frame, "solar_installed_mw", 15000.0).to_numpy(float), 1.0, None)
    th = np.clip(_safe_series(frame, "thermal_announced_mw", 25000.0).to_numpy(float), 1.0, None)
    wcf = da_w.to_numpy(float) / w_cap
    scf = da_s.to_numpy(float) / s_cap
    u = da_res.to_numpy(float) / th

    ctx = history_context if history_context is not None else frame
    pit = _pit_history_stats(idx, ctx)
    X_pub = build_public_linear_features(frame)

    # Clean Orthogonal Nonlinear Physics (zero collinear raw-level bloat)
    xc = pd.DataFrame(index=idx)
    # 1. Wind CF parabola + provider CF curves
    xc["w_cf"] = wcf
    xc["w_cf2"] = wcf ** 2
    xc["w_cf3"] = wcf ** 3
    xc["w_mid_bump"] = np.exp(-((wcf - 0.26) / 0.12) ** 2)
    xc["w_calm"] = np.maximum(0.0, 0.10 - wcf)
    xc["w_high"] = np.maximum(0.0, wcf - 0.40)
    w_provs = pd.DataFrame({i: _safe_series(frame, f"wind_forecaster_{i}") for i in range(1, 5)}, index=idx)
    for i in range(1, 5):
        wi = w_provs[i].to_numpy(float) / w_cap
        xc[f"w{i}_cf"] = wi
        xc[f"w{i}_cf2"] = wi ** 2
    xc["w_f1_m_f4_cf"] = (w_provs[1] - w_provs[4]).to_numpy(float) / w_cap
    xc["w_f1_m_f4_x_wcf"] = xc["w_f1_m_f4_cf"] * wcf
    w_std_raw = w_provs.std(axis=1).to_numpy(float)
    xc["w_std_cf"] = w_std_raw / w_cap
    xc["w_ramp"] = da_w.diff().fillna(0.0).to_numpy(float) / w_cap

    # 2. Solar CF high-sun flip & capacity scaling + solar glut
    s_provs = pd.DataFrame({i: _safe_series(frame, f"solar_forecaster_{i}") for i in range(1, 5)}, index=idx)
    xc["s_cf"] = scf
    xc["s_cf2"] = scf ** 2
    xc["s_cf3"] = scf ** 3
    xc["s_high_kink"] = np.maximum(0.0, scf - 0.48)
    xc["s_high_mw"] = np.maximum(0.0, scf - 0.48) * s_cap / 1e4
    xc["s_mid_bump"] = np.exp(-((scf - 0.34) / 0.12) ** 2) * (scf > 0.02)
    xc["s_f1_m_f4_cf"] = (s_provs[1] - s_provs[4]).to_numpy(float) / s_cap
    xc["s_f1_m_f4_x_scf"] = xc["s_f1_m_f4_cf"] * scf
    xc["s_std_cf"] = s_provs.std(axis=1).to_numpy(float) / s_cap
    xc["solar_glut_mw"] = np.maximum(0.0, -da_res.to_numpy(float)) / 1e3
    xc["day_max_scf"] = pd.Series(scf, index=idx).groupby(day).transform("max").to_numpy(float)

    # 3. 12-month Seasonal Load Wave & Provider Seasonal Bias
    l_provs = pd.DataFrame({i: _safe_series(frame, f"load_forecaster_{i}") for i in range(1, 5)}, index=idx)
    xc["s_doy"] = s_doy
    xc["c_doy"] = c_doy
    xc["s2_doy"] = s2_doy
    xc["c2_doy"] = c2_doy
    xc["lf2_m_lf1"] = (l_provs[2] - l_provs[1]).to_numpy(float) / 1e3
    xc["lf4_m_mean"] = (l_provs[4] - da_l).to_numpy(float) / 1e3
    xc["lf2_x_cdoy"] = xc["lf2_m_lf1"] * c_doy
    xc["lf4_x_shr"] = xc["lf4_m_mean"] * s_hr
    xc["lf4_x_chr"] = xc["lf4_m_mean"] * c_hr
    xc["s_doy_x_shr"] = s_doy * s_hr
    xc["c_doy_x_chr"] = c_doy * c_hr
    xc["is_wknd"] = (idx.dayofweek >= 5).astype(float)
    xc["load_ramp"] = da_l.diff().fillna(0.0).to_numpy(float) / 1e3

    # 4. Pre-gate Forecast Revisions (-9h->-1h and -17h->-9h + daily means)
    rev_res_1_9 = _safe_series(frame, "rev_da_res_1_9", 0.0).fillna(0.0)
    for col in ("rev_load_1_9", "rev_load_1_17", "rev_wind_1_9", "rev_wind_1_17",
                "rev_solar_1_9", "rev_solar_1_17", "rev_da_res_1_9", "rev_da_res_1_17"):
        v = _safe_series(frame, col, 0.0).fillna(0.0)
        xc[col] = v.to_numpy(float) / 1e3
        xc[f"day_{col}"] = v.groupby(day).transform("mean").to_numpy(float) / 1e3

    # 5. Merit-order Nonlinearity, Steepness & Thermal Ramps
    xc["u_low15"] = np.maximum(0.0, 0.15 - u)
    xc["u_mid25"] = np.maximum(0.0, u - 0.25)
    xc["u_high40"] = np.maximum(0.0, u - 0.40)
    xc["u_high50"] = np.maximum(0.0, u - 0.50)
    xc["u2"] = u ** 2
    xc["res_ramp_bwd"] = da_res.diff().fillna(0.0).to_numpy(float) / 1e3
    xc["res_ramp_fwd"] = da_res.diff(-1).fillna(0.0).to_numpy(float) / 1e3
    th_ser = pd.Series(th, index=idx)
    xc["th_jump_1d"] = (th_ser - th_ser.shift(24)).fillna(0.0).to_numpy(float) / 1e3
    xc["th_jump_3d"] = (th_ser - th_ser.shift(72)).fillna(0.0).to_numpy(float) / 1e3
    xc["u_x_rev"] = u * rev_res_1_9.to_numpy(float) / 1e3
    xc["day_mean_u"] = pd.Series(u, index=idx).groupby(day).transform("mean").to_numpy(float)
    xc["day_max_u"] = pd.Series(u, index=idx).groupby(day).transform("max").to_numpy(float)

    # 6. Strictly PIT Pre-gate Physical Errors (NO lagged spreads in physics!)
    for nm in ("rl", "th", "l", "w", "s"):
        xc[f"dm1_morn_{nm}"] = pit[f"dm1_morn_{nm}"].to_numpy(float)
        xc[f"r3_{nm}"] = pit[f"r3_{nm}"].to_numpy(float)
        xc[f"r7_{nm}"] = pit[f"r7_{nm}"].to_numpy(float)
    xc["dm1_morn_rl_decay"] = xc["dm1_morn_rl"] * np.exp(-hr / 10.0)

    # Super-Physics matrix adds raw GW levels, provider diffs, r14/r30 physical lags & harmonics
    xs = xc.copy()
    xs["da_wind_gw"] = da_w.to_numpy(float) / 1e3
    xs["da_solar_gw"] = da_s.to_numpy(float) / 1e3
    xs["da_load_gw"] = da_l.to_numpy(float) / 1e3
    xs["da_res_gw"] = da_res.to_numpy(float) / 1e3
    xs["th_ann_gw"] = th / 1e3
    xs["th_margin_gw"] = (th - da_res.to_numpy(float)) / 1e3
    for i in range(1, 5):
        xs[f"dL{i}_gw"] = (l_provs[i] - da_l).to_numpy(float) / 1e3
        xs[f"dW{i}_gw"] = (w_provs[i] - da_w).to_numpy(float) / 1e3
        xs[f"dS{i}_gw"] = (s_provs[i] - da_s).to_numpy(float) / 1e3
    xs["wind_eq_m_da"] = (w_provs.mean(axis=1) - da_w).to_numpy(float) / 1e3
    xs["solar_eq_m_da"] = (s_provs.mean(axis=1) - da_s).to_numpy(float) / 1e3
    xs["load_std_gw"] = l_provs.std(axis=1).to_numpy(float) / 1e3
    for nm in ("rl", "th", "l", "w", "s"):
        xs[f"r14_{nm}"] = pit[f"r14_{nm}"].to_numpy(float)
        xs[f"r30_{nm}"] = pit[f"r30_{nm}"].to_numpy(float)
    xs["day_mean_wind_gw"] = da_w.groupby(day).transform("mean").to_numpy(float) / 1e3
    xs["day_mean_solar_gw"] = da_s.groupby(day).transform("mean").to_numpy(float) / 1e3
    xs["day_mean_res_gw"] = da_res.groupby(day).transform("mean").to_numpy(float) / 1e3
    xs["wind_x_util"] = wcf * u
    xs["solar_x_util"] = scf * u
    xs["hr_sin"] = s_hr
    xs["hr_cos"] = c_hr
    xs["hr_sin2"] = np.sin(4 * np.pi * hr / 24.0)
    xs["hr_cos2"] = np.cos(4 * np.pi * hr / 24.0)

    diag = pd.DataFrame({
        "util": u,
        "dm1_morn_sp": pit["dm1_morn_sp"].to_numpy(float),
        "rev_1_9": rev_res_1_9.to_numpy(float),
        "wind_std": w_std_raw,
    }, index=idx)

    return (
        X_pub.replace([np.inf, -np.inf], np.nan).fillna(0.0),
        xc.replace([np.inf, -np.inf], np.nan),
        xs.replace([np.inf, -np.inf], np.nan),
        diag,
    )


def fit_pudzian_bazooka(frame: pd.DataFrame) -> PudzianBazookaModel:
    """Fit full-history orthogonal nonlinear physics + crowded public S_pub proxy."""
    labels = frame.dropna(subset=[CLEAR, SETTLE]).sort_index()
    labels = labels[~labels.index.duplicated(keep="last")]
    X_pub, X_clean, X_super, _ = build_pudzian_features(labels, history_context=labels)

    sp = (pd.to_numeric(labels[SETTLE], errors="coerce") - pd.to_numeric(labels[CLEAR], errors="coerce")).clip(-140.0, 140.0)
    pub_model = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=300.0))
    pub_model.fit(X_pub, sp.to_numpy(float))

    da_l, da_w, da_s = _da_mix(labels)
    targets = {
        "load_err": _safe_series(labels, "demand_mw") - da_l,
        "wind_err": _safe_series(labels, "wind_mw") - da_w,
        "solar_err": _safe_series(labels, "solar_mw") - da_s,
        "th_gap": _safe_series(labels, "thermal_available_mw") - _safe_series(labels, "thermal_announced_mw"),
    }

    age_d = (labels.index.max() - labels.index).total_seconds() / 86400.0
    sw_mild = np.power(0.5, age_d / 365.0)

    clean_models: dict[str, tuple[Pipeline, HistGradientBoostingRegressor, float]] = {}
    super_models: dict[str, tuple[Pipeline, HistGradientBoostingRegressor, float]] = {}

    for tname, w_r in PHYS_ERR_SPECS:
        y = targets[tname]
        ok = y.notna()
        y_vals = y.loc[ok].clip(-4500.0, 4500.0).to_numpy(float)

        # Clean orthogonal model (full history, NO decay -> preserves full 12-month seasonal wave!)
        rc = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=400.0))
        rc.fit(X_clean.loc[ok], y_vals)
        hc = HistGradientBoostingRegressor(
            learning_rate=0.03, max_iter=150, max_leaf_nodes=12,
            min_samples_leaf=90, l2_regularization=30.0, random_state=42,
        )
        hc.fit(X_clean.loc[ok], y_vals)
        clean_models[tname] = (rc, hc, w_r)

        # Super-physics model (mild 365d recency + r14/r30 lags)
        rs = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=450.0))
        rs.fit(X_super.loc[ok], y_vals, ridge__sample_weight=sw_mild[ok.to_numpy()])
        hs = HistGradientBoostingRegressor(
            learning_rate=0.03, max_iter=160, max_leaf_nodes=12,
            min_samples_leaf=90, l2_regularization=30.0, random_state=42,
        )
        hs.fit(X_super.loc[ok], y_vals, sample_weight=sw_mild[ok.to_numpy()])
        super_models[tname] = (rs, hs, w_r)

    return PudzianBazookaModel(
        pub_model=pub_model,
        clean_models=clean_models,
        super_models=super_models,
        pub_columns=tuple(X_pub.columns),
        clean_columns=tuple(X_clean.columns),
        super_columns=tuple(X_super.columns),
    )


def compute_online_crowd_state(
    model: PudzianBazookaModel,
    target_idx: pd.DatetimeIndex,
    history_context: pd.DataFrame | None,
    *,
    hl_dev: float = PUDZIAN_HL_DEV,
    hl_lvl: float = PUDZIAN_HL_LVL,
    hl_reg: float = PUDZIAN_HL_REG,
    reg_prior: float = PUDZIAN_REG_PRIOR,
    lag_days: int = 2,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Strictly PIT online two-part crowd estimator (uses only settled days <= D - lag_days).

    Returns per-row arrays `(g_pub, r_dev, r_lvl)` aligned to `target_idx`.
    """
    n = len(target_idx)
    zeros = (np.zeros(n, dtype=float), np.zeros(n, dtype=float), np.zeros(n, dtype=float))
    if history_context is None or history_context.empty:
        return zeros

    h = history_context.dropna(subset=[CLEAR, SETTLE]).sort_index()
    h = h[~h.index.duplicated(keep="last")]
    if len(h) < 120:
        return zeros

    da_l, da_w, da_s = _da_mix(h)
    eR = (_safe_series(h, "demand_mw") - da_l) - (_safe_series(h, "wind_mw") - da_w) - (_safe_series(h, "solar_mw") - da_s)
    eT = _safe_series(h, "thermal_available_mw") - _safe_series(h, "thermal_announced_mw")
    sp = _safe_series(h, SETTLE) - _safe_series(h, CLEAR)
    resid = (sp - (B_R * eR + B_T * eT)).clip(-120.0, 120.0)
    ok = resid.notna()
    if ok.sum() < 120:
        return zeros

    h_ok = h.loc[ok]
    X_pub_h = build_public_linear_features(h_ok).reindex(columns=list(model.pub_columns), fill_value=0.0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        s_pub_h = model.pub_model.predict(X_pub_h)

    df_h = pd.DataFrame({
        "resid": resid.loc[ok].to_numpy(float),
        "s_pub": s_pub_h,
        "day": h_ok.index.normalize(),
        "hour": h_ok.index.hour,
    })
    by_day = {d: g for d, g in df_h.groupby("day")}
    all_days = sorted(by_day.keys())
    target_days = sorted(target_idx.normalize().unique())

    decay_reg = 0.5 ** (1.0 / hl_reg)
    decay_dev = 0.5 ** (1.0 / hl_dev)
    decay_lvl = 0.5 ** (1.0 / hl_lvl)

    s_xx, s_xy = 0.0, 0.0
    dev_num = np.zeros(24, dtype=float)
    dev_den = np.zeros(24, dtype=float)
    lvl_num, lvl_den = 0.0, 0.0
    n_obs = 0

    day_state: dict[pd.Timestamp, tuple[float, np.ndarray, float]] = {}
    ptr = 0
    for d in target_days:
        cut = d - pd.Timedelta(days=lag_days)
        while ptr < len(all_days) and all_days[ptr] <= cut:
            g = by_day[all_days[ptr]]
            if len(g) >= 18:
                r = g["resid"].to_numpy(float)
                sp_v = g["s_pub"].to_numpy(float)
                hrs = g["hour"].to_numpy(int)

                s_xx = decay_reg * s_xx + float(np.sum((sp_v - sp_v.mean()) ** 2))
                s_xy = decay_reg * s_xy + float(np.sum((sp_v - sp_v.mean()) * (r - r.mean())))
                g_cur = float(np.clip(s_xy / (s_xx + reg_prior), -1.4, 0.4))

                r_rem = r - g_cur * sp_v
                r_mean = float(np.mean(r_rem))
                r_dev = r_rem - r_mean

                dev_num *= decay_dev
                dev_den *= decay_dev
                for h_i, val in zip(hrs, r_dev):
                    dev_num[h_i] += val
                    dev_den[h_i] += 1.0

                lvl_num = decay_lvl * lvl_num + r_mean
                lvl_den = decay_lvl * lvl_den + 1.0
                n_obs += 1
            ptr += 1

        if n_obs >= 5:
            g_pub = float(np.clip(s_xy / (s_xx + reg_prior), -1.4, 0.4))
            prof = np.where(dev_den > 1e-6, dev_num / np.maximum(dev_den, 1e-6), 0.0)
            prof = prof - prof.mean()
            lvl = float(lvl_num / max(lvl_den, 1e-6))
        else:
            g_pub, prof, lvl = 0.0, np.zeros(24, dtype=float), 0.0
        day_state[d] = (g_pub, prof, lvl)

    g_arr = np.empty(n, dtype=float)
    dev_arr = np.empty(n, dtype=float)
    lvl_arr = np.empty(n, dtype=float)
    for i, ts in enumerate(target_idx):
        gp, pr, lv = day_state[ts.normalize()]
        g_arr[i] = gp
        dev_arr[i] = pr[ts.hour]
        lvl_arr[i] = lv
    return g_arr, dev_arr, lvl_arr


def predict_pudzian_edge(
    model: PudzianBazookaModel,
    outlook: pd.DataFrame,
    history_context: pd.DataFrame | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, pd.DataFrame]:
    """Return `(edge_eur, p_pudzian, tail_mult, diag)` for each hour in `outlook`."""
    X_pub, X_clean, X_super, diag = build_pudzian_features(outlook, history_context=history_context)
    X_pub = X_pub.reindex(columns=list(model.pub_columns), fill_value=0.0)
    X_clean = X_clean.reindex(columns=list(model.clean_columns))
    X_super = X_super.reindex(columns=list(model.super_columns))

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        s_pub = model.pub_model.predict(X_pub)
        c_preds, s_preds = {}, {}
        for tname, _ in PHYS_ERR_SPECS:
            rc, hc, wc = model.clean_models[tname]
            c_preds[tname] = wc * rc.predict(X_clean) + (1.0 - wc) * hc.predict(X_clean)
            rs, hs, ws = model.super_models[tname]
            s_preds[tname] = ws * rs.predict(X_super) + (1.0 - ws) * hs.predict(X_super)

    p_clean = B_R * (c_preds["load_err"] - c_preds["wind_err"] - c_preds["solar_err"]) + B_T * c_preds["th_gap"]
    p_super = B_R * (s_preds["load_err"] - s_preds["wind_err"] - s_preds["solar_err"]) + B_T * s_preds["th_gap"]
    p_pudzian = 0.50 * p_clean + 0.50 * p_super

    g_pub, r_dev, r_lvl = compute_online_crowd_state(model, outlook.index, history_context)
    edge = (
        p_pudzian
        + g_pub * s_pub
        + PUDZIAN_W_DEV * r_dev
        + PUDZIAN_W_LVL * np.clip(r_lvl, -PUDZIAN_LVL_CLIP, PUDZIAN_LVL_CLIP)
    )

    # Strictly PIT Tail-Hunting Leverage Multiplier M_tail in [1.0, 1.85]
    day = outlook.index.normalize()
    day_e = pd.Series(edge, index=outlook.index).groupby(day).transform("mean").to_numpy(float)
    morn_sp = diag["dm1_morn_sp"].fillna(0.0).to_numpy(float)
    rev = np.abs(diag["rev_1_9"].fillna(0.0).to_numpy(float))
    w_std = diag["wind_std"].fillna(0.0).to_numpy(float)

    tail_mult = np.ones(len(outlook), dtype=float)
    same_sign = (np.sign(morn_sp) == np.sign(edge)) & (np.abs(morn_sp) >= 8.0) & (np.abs(edge) >= 4.0)
    tail_mult += np.where(same_sign, 0.35, 0.0)
    tail_mult += np.where((rev >= 400.0) | (w_std >= 950.0), 0.25, 0.0)
    tail_mult += np.where(np.abs(day_e) >= 10.0, 0.25, 0.0)

    diag = diag.copy()
    diag["s_pub"] = s_pub
    diag["p_pudzian"] = p_pudzian
    diag["g_pub"] = g_pub
    diag["r_dev"] = r_dev
    diag["r_lvl"] = r_lvl
    diag["edge"] = edge
    diag["tail_mult"] = tail_mult
    return edge, p_pudzian, tail_mult, diag


def size_pudzian_targets(
    edge: np.ndarray,
    util: np.ndarray,
    tail_mult: np.ndarray,
    cap_mw: float,
    *,
    s: float = PUDZIAN_S,
    tau: float = PUDZIAN_TAU,
    power: float = PUDZIAN_POWER,
) -> np.ndarray:
    """Optimal-impact convex directional MW targets (0 MW on dead hours, full +-cap on tail hits)."""
    lam = regime_lambda_vec(util)
    kappa = s * (FB + lam)
    mag = np.maximum(0.0, np.abs(edge) - tau)
    if power != 1.0:
        mag = np.power(mag, power)
    q = np.sign(edge) * tail_mult * mag / (2.0 * kappa)
    return np.clip(np.where(np.isfinite(q), q, 0.0), -cap_mw, cap_mw)


def build_pudzian_orders(
    brief: dict,
    pred_da: np.ndarray,
    edge: np.ndarray,
    util: np.ndarray,
    tail_mult: np.ndarray,
    *,
    cap_fraction: float = 1.0,
    mkt_offset: float = PUDZIAN_MKT_OFFSET,
    s: float = PUDZIAN_S,
    tau: float = PUDZIAN_TAU,
    power: float = PUDZIAN_POWER,
) -> list[Order]:
    """Construct zero-adverse-selection 100% marketable directional Order list."""
    caps = brief["order_constraints"]
    floor = float(caps["price_floor_eur_mwh"])
    ceiling = float(caps["price_cap_eur_mwh"])
    max_rows = int(caps["max_orders_per_side_per_product"])
    if max_rows <= 0:
        return []
    buy_cap = max(0.0, float(caps["max_buy_mw_per_product"]) * cap_fraction)
    sell_cap = max(0.0, float(caps["max_sell_mw_per_product"]) * cap_fraction)
    cap_ref = max(buy_cap, sell_cap)

    q_star = size_pudzian_targets(edge, util, tail_mult, cap_ref, s=s, tau=tau, power=power)

    orders: list[Order] = []
    for i, delivery in enumerate(brief["products"]):
        q = float(q_star[i])
        c_da = float(pred_da[i])
        if not (math.isfinite(q) and math.isfinite(c_da)):
            continue
        abs_q = abs(q)
        if abs_q < 0.5:  # skip dust/noise hours completely
            continue
        if q > 0.0:
            vol = min(abs_q, buy_cap)
            if vol >= MIN_ORDER_MW:
                px = round(min(ceiling, max(floor, c_da + mkt_offset)), 4)
                orders.append(Order(delivery, "buy", px, round(vol, 3)))
        else:
            vol = min(abs_q, sell_cap)
            if vol >= MIN_ORDER_MW:
                px = round(min(ceiling, max(floor, c_da - mkt_offset)), 4)
                orders.append(Order(delivery, "sell", px, round(vol, 3)))
    return orders
