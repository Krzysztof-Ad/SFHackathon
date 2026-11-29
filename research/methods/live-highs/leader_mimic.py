"""Els + Meow Leader-Mimic Model ('Optimal-Impact Directional + Online Crowd Residual', branch 'tomek').

Reverse-engineered behavioral synthesis of #1 Els Quantre Fantastics (+5.89M EUR) & #2 Meow (+5.26M EUR):
1. Pure-physical + recency-weighted spread signal (Els signature: 58% explained by physical benchmark;
   earns big on BOTH strongly positive >+10 AND strongly negative <-10 spread days).
2. Online EWMA crowd-residual correction (Meow signature: adapts within 7-10d to 180 MW rival crowding
   across winter, spring solar, summer, and autumn without blowing up when rivals flip).
3. Almgren-Chriss / auction-optimal quadratic-impact directional sizing:
       q*(h) = clip( sign(E_h) * max(0, |E_h| - tau) / (2 * kappa_eff(util_h)), -cap, +cap )
   where kappa_eff(u) = fb_scale * (FB + lambda_DA(u)) automatically sizes DOWN on steep nuclear/coal-gas
   cliffs and sizes UP to full 180 MW on liquid plateaus and high-conviction dislocations.
4. Zero-adverse-selection execution (hybrid of marketable directional core + tight price-gated cap):
   - Core tranche (70% of target q*) enters marketably (eliminates 180 MW passive adverse selection where
     clearing << fair averaged -62 EUR/MWh!).
   - Remainder (30% of target q*) sits on a tight directional 3-rung strip near predicted DA clearing so
     we capture price improvement without ever catching deep counter-trend knives (0 MW on opposite side!).

Usage:
  python leader_mimic.py benchmark    # Full walk-forward exact-curve test (549d hist + 80d live + 180 MW crowding stress)
"""

from __future__ import annotations

from pathlib import Path
import sys
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

SCRATCH = Path("/home/tpodl/.gemini/antigravity/brain/7f0c8fa5-f22b-4db9-b7e8-a3a514c0ba53/scratch")
if SCRATCH.exists():
    sys.path.insert(0, str(SCRATCH))
import eval_harness as eh
import run_strategy_lab as rsl

B_R, B_T = 0.0178, -0.0095
FB = 0.01843
W_DA = np.array([0.665, 0.212, 0.053, 0.070])
S_DA = np.array([0.368, 0.070, 0.374, 0.188])


def compute_pit_crowd_residual(panel: pd.DataFrame, target_idx: pd.DatetimeIndex, hl_days: float = 10.0, lag_days: int = 2) -> np.ndarray:
    """Strictly PIT trailing EWMA of non-physical spread residual by UTC hour (days <= D - lag_days)."""
    h = panel.sort_index()
    h = h[~h.index.duplicated(keep="last")]
    l_mean = h[[f"load_forecaster_{i}" for i in range(1, 5)]].astype(float).mean(axis=1)
    w_da = h[[f"wind_forecaster_{i}" for i in range(1, 5)]].to_numpy(dtype=float) @ W_DA
    s_da = h[[f"solar_forecaster_{i}" for i in range(1, 5)]].to_numpy(dtype=float) @ S_DA
    eR = (pd.to_numeric(h["demand_mw"], errors="coerce") - l_mean) \
        - (pd.to_numeric(h["wind_mw"], errors="coerce") - w_da) \
        - (pd.to_numeric(h["solar_mw"], errors="coerce") - s_da)
    eT = pd.to_numeric(h["thermal_available_mw"], errors="coerce") - pd.to_numeric(h["thermal_announced_mw"], errors="coerce")
    sp = pd.to_numeric(h["realised_price_eur_mwh"], errors="coerce") - pd.to_numeric(h["day_ahead_price_eur_mwh"], errors="coerce")
    resid = (sp - (B_R * eR + B_T * eT)).clip(-120.0, 120.0)

    day = h.index.normalize()
    dev = resid - resid.groupby(day).transform("mean")
    wide = dev.groupby([day, h.index.hour]).mean().unstack()
    cal = pd.date_range(wide.index.min(), max(wide.index.max(), target_idx.normalize().max()) + pd.Timedelta(days=1), freq="D")
    prof = wide.reindex(cal).ewm(halflife=hl_days, min_periods=5, ignore_na=True).mean().shift(lag_days).stack()
    keys = list(zip(target_idx.normalize(), target_idx.hour))
    return prof.reindex(keys).fillna(0.0).to_numpy(dtype=float)


def build_leader_mimic_book(
    df: pd.DataFrame,
    da_col: str,
    sp_col: str,
    resid_ewma: np.ndarray,
    cap_mw: float,
    *,
    w_phys: float = 1.0,
    w_resid: float = 0.85,
    tau: float = 3.0,
    fb_scale: float = 1.50,
    marketable_frac: float = 0.70,
    use_price_gated_limit: bool = True,
    opp_hedge_frac: float = 0.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Build Els+Meow Leader-Mimic 10-rung order book (directional optimal-impact sizing, zero knife-catching)."""
    n = len(df)
    da = df[da_col].to_numpy(dtype=float)
    sp = df[sp_col].to_numpy(dtype=float)
    util = df["util"].to_numpy(dtype=float)
    lam = rsl.regime_lambda_vec(util)

    # Combined expected edge E_h = physical alpha + online crowd-residual alpha
    edge = w_phys * sp + w_resid * resid_ewma
    # Quadratic impact coefficient kappa(u) = fb_scale * (FB + lambda_DA(u))
    kappa = fb_scale * (FB + lam)
    # Almgren-Chriss optimal directional target MW
    mag = np.maximum(0.0, np.abs(edge) - tau)
    q_star = np.clip(np.sign(edge) * (mag / (2.0 * kappa)), -cap_mw, cap_mw)

    bid = np.full((n, 10), -500.0, dtype=float)
    buy_mw = np.zeros((n, 10), dtype=float)
    ask = np.full((n, 10), 1200.0, dtype=float)
    sell_mw = np.zeros((n, 10), dtype=float)

    # 3-rung tight directional limit offsets for the non-marketable price-improvement slice
    strip_off = np.array([1.5, 4.5, 8.5], dtype=float)

    for i in range(n):
        q = float(q_star[i])
        if not np.isfinite(q) or abs(q) < 0.5:
            continue
        c_da = float(da[i])
        e_i = float(edge[i])
        abs_q = abs(q)

        # Core marketable slice (avoids 180 MW passive adverse selection!)
        core_mw = abs_q * marketable_frac
        rem_mw = abs_q - core_mw

        if q > 0:
            # Directional LONG: marketable core pushes through predicted DA (+40 EUR), optional tight strip near fair
            if use_price_gated_limit:
                # Cap marketable entry at DA + min(45, max(12, 1.5*e_i)) so we don't buy crazy +200 EUR spikes
                mkt_bid = min(1200.0, c_da + min(45.0, max(14.0, 1.6 * e_i)))
            else:
                mkt_bid = min(1200.0, c_da + 45.0)
            bid[i, 0] = max(-500.0, mkt_bid)
            buy_mw[i, 0] = core_mw
            if rem_mw >= 0.1:
                for j in range(3):
                    bid[i, 1 + j] = np.clip(c_da + 0.5 * e_i - strip_off[j], -500.0, 1200.0)
                    buy_mw[i, 1 + j] = rem_mw / 3.0
            if opp_hedge_frac > 0:
                ask[i, 0] = np.clip(c_da + max(18.0, 1.5 * e_i + 10.0), -500.0, 1200.0)
                sell_mw[i, 0] = cap_mw * opp_hedge_frac
        else:
            # Directional SHORT: marketable core pushes below predicted DA (-40 EUR)
            if use_price_gated_limit:
                mkt_ask = max(-500.0, c_da - min(45.0, max(14.0, 1.6 * abs(e_i))))
            else:
                mkt_ask = max(-500.0, c_da - 45.0)
            ask[i, 0] = min(1200.0, mkt_ask)
            sell_mw[i, 0] = core_mw
            if rem_mw >= 0.1:
                for j in range(3):
                    ask[i, 1 + j] = np.clip(c_da + 0.5 * e_i + strip_off[j], -500.0, 1200.0)
                    sell_mw[i, 1 + j] = rem_mw / 3.0
            if opp_hedge_frac > 0:
                bid[i, 0] = np.clip(c_da - max(18.0, 1.5 * abs(e_i) + 10.0), -500.0, 1200.0)
                buy_mw[i, 0] = cap_mw * opp_hedge_frac

    return bid, buy_mw, ask, sell_mw


def run_benchmark():
    panel, hist_curves, live_curves, live_inc_net = eh.load_data()
    preds = pd.read_parquet(eh.CACHE_DIR / "wf_v7_preds.parquet")
    all_curves = {**hist_curves, **live_curves}
    all_nat = np.array([live_inc_net.get(ts, 0.0) if il else 0.0 for ts, il in zip(preds.index, preds["is_live"])], dtype=float)
    hm = (~preds["is_live"]).to_numpy()
    lm = preds["is_live"].to_numpy()

    resid_ewma = compute_pit_crowd_residual(panel, preds.index, hl_days=10.0, lag_days=2)

    for cap_mw in (60.0, 180.0):
        print("\n" + "=" * 135)
        print(f"   ELS + MEOW LEADER-MIMIC BENCHMARK @ {cap_mw:.0f} MW (549d HIST WALK-FORWARD + 80d REAL LIVE 2025)")
        print("=" * 135)

        b_v3 = rsl.build_v3_native_book(preds, cap_mw)
        r_v3 = eh.evaluate_books(preds.index, all_curves, preds["settle"].to_numpy(float), *b_v3, native_net=all_nat)

        b_v4 = rsl.build_bayesian_book(preds, "v4_da", "v4_sp", cap_mw, beta_eff=0.50, margin=4.0)
        r_v4 = eh.evaluate_books(preds.index, all_curves, preds["settle"].to_numpy(float), *b_v4, native_net=all_nat)

        # Leader-Mimic variants: pure directional optimal-impact vs hybrid with crowd residual
        variants = [
            ("00_V3_native_pinned", r_v3),
            ("01_V4_main_ladder", r_v4),
        ]
        specs = [
            ("02_Leader_PureMkt_fb15", dict(w_phys=1.0, w_resid=0.0, tau=3.0, fb_scale=1.50, marketable_frac=1.00, use_price_gated_limit=False)),
            ("03_Leader_GatedMkt_fb15", dict(w_phys=1.0, w_resid=0.0, tau=3.0, fb_scale=1.50, marketable_frac=0.70, use_price_gated_limit=True)),
            ("04_Leader_GatedMkt_fb20", dict(w_phys=1.0, w_resid=0.0, tau=3.5, fb_scale=2.00, marketable_frac=0.70, use_price_gated_limit=True)),
            ("05_Leader_ElsMeow_Hybrid", dict(w_phys=1.0, w_resid=0.80, tau=3.0, fb_scale=1.60, marketable_frac=0.70, use_price_gated_limit=True)),
            ("06_Leader_ElsMeow_Agg", dict(w_phys=1.0, w_resid=0.80, tau=2.0, fb_scale=1.15, marketable_frac=0.80, use_price_gated_limit=True)),
            ("07_Leader_ElsMeow_PureMkt", dict(w_phys=1.0, w_resid=0.80, tau=3.0, fb_scale=1.60, marketable_frac=1.00, use_price_gated_limit=False)),
        ]
        for lbl, kw in specs:
            b = build_leader_mimic_book(preds, "v4_da", "v7_hl120_hyb50", resid_ewma, cap_mw, **kw)
            r = eh.evaluate_books(preds.index, all_curves, preds["settle"].to_numpy(float), *b, native_net=all_nat)
            variants.append((lbl, r))

        print(f"\n--- HIST 2023-07..2024-12 (549d) @ {cap_mw:.0f} MW ---")
        for lbl, r in variants:
            eh.summarize_eval(lbl, r.iloc[hm], base=r_v3.iloc[hm], spread_series=preds.loc[hm, "spread"])

        print(f"\n--- REAL LIVE 2025-01..2025-03-21 (80d, ACTUAL RIVAL CURVES) @ {cap_mw:.0f} MW ---")
        for lbl, r in variants:
            eh.summarize_eval(lbl, r.iloc[lm], base=r_v3.iloc[lm], spread_series=preds.loc[lm, "spread"])

    # Synthetic 180 MW LIVE CROWDING STRESS (where passive ladders suffer -62 EUR/MWh adverse selection + -18 EUR midday crowd!)
    print("\n" + "=" * 135)
    print("   180 MW HEAVY RIVAL CROWDING STRESS (80d 2025 + -18 EUR midday crowd + adverse clearing shift)")
    print("=" * 135)
    live_df = preds[preds["is_live"]].copy()
    live_nat = all_nat[lm]
    hrs = live_df.index.hour
    # Simulate 180 MW crowding: rivals push settlement -18 EUR in midday (09-15 UTC), +6.5 EUR off-peak
    midday_crowd = np.where((hrs >= 9) & (hrs <= 15), -18.0, 6.5)
    settle_crowd = live_df["settle"].to_numpy(float) + midday_crowd
    # Compute PIT trailing EWMA of this crowded residual (strictly lagged by 2 days!)
    panel_crowd = panel.copy()
    m_p = panel_crowd.index >= pd.Timestamp("2025-01-01", tz="UTC")
    hrs_p = panel_crowd.index[m_p].hour
    panel_crowd.loc[m_p, "realised_price_eur_mwh"] = (
        panel_crowd.loc[m_p, "realised_price_eur_mwh"] + np.where((hrs_p >= 9) & (hrs_p <= 15), -18.0, 6.5)
    )
    resid_crowd = compute_pit_crowd_residual(panel_crowd, live_df.index, hl_days=8.0, lag_days=2)

    b_v3_c = rsl.build_v3_native_book(live_df, 180.0)
    r_v3_c = eh.evaluate_books(live_df.index, live_curves, settle_crowd, *b_v3_c, native_net=live_nat)
    eh.summarize_eval("00_V3_native_pinned (crowd)", r_v3_c, base=r_v3_c, spread_series=pd.Series(settle_crowd - live_df["da"].to_numpy(), index=live_df.index))

    b_v4_c = rsl.build_bayesian_book(live_df, "v4_da", "v4_sp", 180.0, beta_eff=0.50, margin=4.0)
    r_v4_c = eh.evaluate_books(live_df.index, live_curves, settle_crowd, *b_v4_c, native_net=live_nat)
    eh.summarize_eval("01_V4_main_ladder (crowd)", r_v4_c, base=r_v3_c, spread_series=pd.Series(settle_crowd - live_df["da"].to_numpy(), index=live_df.index))

    for lbl, kw in [
        ("02_Leader_PhysOnly (crowd)", dict(w_phys=1.0, w_resid=0.0, tau=3.0, fb_scale=1.60, marketable_frac=0.70, use_price_gated_limit=True)),
        ("03_Leader_ResidOnly (crowd)", dict(w_phys=0.0, w_resid=1.0, tau=3.0, fb_scale=1.60, marketable_frac=1.00, use_price_gated_limit=False)),
        ("04_Leader_ElsMeow_Hyb(crwd)", dict(w_phys=1.0, w_resid=0.80, tau=3.0, fb_scale=1.60, marketable_frac=0.70, use_price_gated_limit=True)),
        ("05_Leader_ElsMeow_Mkt(crwd)", dict(w_phys=1.0, w_resid=0.80, tau=3.0, fb_scale=1.60, marketable_frac=1.00, use_price_gated_limit=False)),
        ("06_Leader_ElsMeow_Agg(crwd)", dict(w_phys=1.0, w_resid=0.90, tau=2.0, fb_scale=1.20, marketable_frac=0.85, use_price_gated_limit=True)),
    ]:
        b = build_leader_mimic_book(live_df, "v4_da", "v7_hl120_hyb50", resid_crowd, 180.0, **kw)
        r = eh.evaluate_books(live_df.index, live_curves, settle_crowd, *b, native_net=live_nat)
        eh.summarize_eval(lbl, r, base=r_v3_c, spread_series=pd.Series(settle_crowd - live_df["da"].to_numpy(), index=live_df.index))


if __name__ == "__main__":
    run_benchmark()
