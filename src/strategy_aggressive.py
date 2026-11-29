"""High-convexity aggressive challenger strategy for upside capture at 60/180 MW.

Reuses the V4 physical fair-value engine (sfhackathon.strategy) and concentrates risk into
high-conviction directional and trend-confirmed hours:
- Stronger Bayesian spread amplification (beta_eff = 0.62, reach_cap = 50 EUR/MWh) to push
  through rival bids on strong physical dislocations.
- Strictly point-in-time same-sign pre-gate trend confirmation (D-2 12:00..D-1 11:00 UTC)
  and high-conviction attack mode (|S_hat| >= 12 EUR/MWh): tight front-loaded rungs on the
  aligned side, opposite side pulled outward to avoid self-hedging into trends.
- Midday (10-15 UTC) sell pull-back unless strongly bearish, plus back-loaded passive rungs
  at 180 MW on noisy flat hours to limit quadratic settlement self-impact.
"""

import argparse
from dataclasses import dataclass
import math

import numpy as np
import pandas as pd

from sf_hackathon_client import Order, download_history
from sfhackathon import connect
from sfhackathon.strategy import (
    CACHE,
    CLEAR,
    MAX_LADDER_RUNGS,
    MIN_ORDER_MW,
    SETTLE,
    FairValueModel,
    _fetch_live_commodities,
    _regime_lambda,
    _replay_fills,
    attach_commodities,
    attach_revisions,
    compute_revisions_from_rows,
    fit_settlement,
    indexed,
    load_commodities,
    load_revisions,
    predict_components,
    validate_orders,
)

# High-convexity quoting constants (all prices in EUR/MWh).
BETA_EFF = 0.62  # Stronger conditional amplification than defensive 0.50 to chase tail moves.
REACH_CAP = 50.0  # Wider cap around predicted DA so extreme physical signals are not clipped flat.
IMPACT_BETA = 0.50  # Assumed settlement self-impact multiple of DA curve slope.

MARGIN_PASSIVE = 3.5  # Disciplined margin on low-conviction hours to avoid self-impact bleed.
MARGIN_ATTACK = 1.8  # Tight aligned-side margin during conviction/trend-confirmed attack hours.
OPPOSITE_PULLBACK = 12.0  # Extra EUR/MWh cushion on the counter-trend side during attack hours.
MIDDAY_SELL_PULLBACK = 14.0  # Extra EUR/MWh cushion on 10-15 UTC sells unless strongly bearish.

CONVICTION_THRESHOLD = 12.0  # |S_hat| EUR/MWh required to enter high-conviction attack mode.
TREND_SPREAD_MIN = 5.0  # Minimum |S_hat| EUR/MWh to pair with same-sign pre-gate trend.
TREND_PREGATE_MIN = 8.0  # Minimum |pregate_spread| EUR/MWh to confirm trend persistence.
PREGATE_CLIP = 140.0  # Winsorization bound on realised pre-gate hourly spreads (EUR/MWh).
PREGATE_MIN_HOURS = 18  # Minimum realised hours in [gate - 24h, gate) to trust pre-gate trend.
SETTLE_FEEDBACK = 0.01843  # Estimated settlement self-impact (EUR/MWh per net MW) for replay diagnostics.

# 10-rung weight profiles (normalized internally to the active rung count and MW cap).
WEIGHTS_FRONT = np.array([2.2, 1.8, 1.4, 1.1, 0.9, 0.75, 0.65, 0.5, 0.4, 0.3], dtype=float)
WEIGHTS_EQUAL = np.ones(10, dtype=float)
WEIGHTS_BACK = np.array([0.5, 0.6, 0.7, 0.8, 0.95, 1.1, 1.2, 1.3, 1.4, 1.45], dtype=float)


@dataclass(frozen=True)
class AggressiveConfig:
    """Tunable aggressiveness knobs for high-convexity quoting (all price values in EUR/MWh)."""

    beta_eff: float = BETA_EFF
    reach_cap: float = REACH_CAP
    margin_passive: float = MARGIN_PASSIVE
    margin_attack: float = MARGIN_ATTACK
    opposite_pullback: float = OPPOSITE_PULLBACK
    midday_sell_pullback: float = MIDDAY_SELL_PULLBACK
    conviction_threshold: float = CONVICTION_THRESHOLD
    trend_spread_min: float = TREND_SPREAD_MIN
    trend_pregate_min: float = TREND_PREGATE_MIN
    attack_slope_scale: float = 0.55  # Compress ladder slope on aligned attack side for faster fills.
    passive_slope_scale: float = 1.0


def _split_weighted_mw(cap_mw: float, weights: np.ndarray, n_rungs: int) -> list[float]:
    """Split cap_mw across n_rungs proportionally to weights in exact integer-kW increments.

    Args:
        cap_mw: Maximum side volume in MW for one hourly product.
        weights: Positive relative rung weights (interpolated if len(weights) != n_rungs).
        n_rungs: Number of order rows allowed on this side.

    Returns:
        List of positive MW volumes whose sum never exceeds cap_mw.
    """
    total_kw = int(math.floor(cap_mw * 1000.0 + 1e-9))
    if total_kw <= 0 or n_rungs <= 0:
        return []
    n = min(n_rungs, total_kw)
    if len(weights) == n:
        w = np.asarray(weights, dtype=float)
    else:
        w = np.interp(np.linspace(0.0, 1.0, n), np.linspace(0.0, 1.0, len(weights)), weights)
    w = np.maximum(w, 1e-6)
    raw_kw = total_kw * (w / w.sum())
    alloc = np.floor(raw_kw).astype(int)
    remainder = total_kw - int(alloc.sum())
    if remainder > 0:
        # Distribute leftover kW to rungs with the largest fractional parts so total equals total_kw.
        order = np.argsort(-(raw_kw - alloc))
        alloc[order[:remainder]] += 1
    return [kw / 1000.0 for kw in alloc if kw >= 1]


def compute_pregate_spread(
    products: pd.DatetimeIndex | list[pd.Timestamp],
    history_context: pd.DataFrame | None,
) -> np.ndarray:
    """Compute strictly point-in-time 24h pre-gate realised mean spread for each product hour.

    For delivery day D (UTC), the simulated gate is D 00:00 UTC - 12h. Only hours with
    delivery_utc + 1h <= gate and delivery_utc >= gate - 24h are averaged, requiring at least
    PREGATE_MIN_HOURS finite spreads; otherwise NaN is returned for that day.

    Args:
        products: Delivery start timestamps in UTC.
        history_context: Hourly DataFrame indexed by UTC delivery timestamp with CLEAR and SETTLE.

    Returns:
        1D float array aligned to products (EUR/MWh, or NaN when pre-gate history is incomplete).
    """
    idx = pd.DatetimeIndex(products)
    if idx.tz is None:
        idx = idx.tz_localize("UTC")
    else:
        idx = idx.tz_convert("UTC")
    out = np.full(len(idx), np.nan, dtype=float)
    if history_context is None or history_context.empty:
        return out
    if CLEAR not in history_context.columns or SETTLE not in history_context.columns:
        return out

    hist = history_context[[CLEAR, SETTLE]].dropna().sort_index()
    if hist.empty:
        return out
    ts_ns = hist.index.tz_convert("UTC").asi8
    spreads = np.clip((hist[SETTLE] - hist[CLEAR]).to_numpy(dtype=float), -PREGATE_CLIP, PREGATE_CLIP)

    day_starts = idx.normalize()
    unique_days, inverse = np.unique(day_starts.asi8, return_inverse=True)
    hour_ns = int(pd.Timedelta(hours=1).value)
    day_means = np.full(len(unique_days), np.nan, dtype=float)
    for pos, day_ns in enumerate(unique_days):
        gate_ns = day_ns - 12 * hour_ns
        lo = int(np.searchsorted(ts_ns, gate_ns - 24 * hour_ns, side="left"))
        hi = int(np.searchsorted(ts_ns, gate_ns - hour_ns, side="right"))
        if hi - lo >= PREGATE_MIN_HOURS:
            day_means[pos] = float(np.mean(spreads[lo:hi]))
    return day_means[inverse]


def build_aggressive_orders(
    brief: dict,
    pred_da: np.ndarray,
    pred_sp: np.ndarray,
    util: np.ndarray | None = None,
    *,
    pregate_sp: np.ndarray | None = None,
    cap_fraction: float = 1.0,
    config: AggressiveConfig = AggressiveConfig(),
) -> tuple[Order, ...]:
    """Build high-convexity two-sided orders sized to the active brief constraints.

    Attacks strongly on hours with either high physical conviction (|pred_sp| >= conviction_threshold)
    or same-sign pre-gate trend confirmation (sign(pregate_sp) == sign(pred_sp)), front-loading the
    aligned side tightly while pulling the opposite side outward. Passive hours stay disciplined and
    back-load volume when side caps exceed 100 MW to curb quadratic settlement self-impact.

    Args:
        brief: Round brief dict containing 'products' and 'order_constraints'.
        pred_da: Predicted day-ahead clearing prices (EUR/MWh).
        pred_sp: Predicted settlement-minus-clearing spreads (EUR/MWh).
        util: Optional thermal utilisation ratios for local curve-slope scaling.
        pregate_sp: Optional strictly PIT 24h pre-gate realised mean spread per product (EUR/MWh).
        cap_fraction: Fraction of per-side MW cap to deploy (0..1).
        config: AggressiveConfig parameters.

    Returns:
        Tuple of validated Order objects compliant with the round brief.
    """
    caps = brief["order_constraints"]
    max_rows = min(int(caps["max_orders_per_side_per_product"]), MAX_LADDER_RUNGS)
    if max_rows <= 0:
        return ()
    buy_cap = max(0.0, float(caps["max_buy_mw_per_product"]) * cap_fraction)
    sell_cap = max(0.0, float(caps["max_sell_mw_per_product"]) * cap_fraction)
    denom = max(0.15, 1.0 - config.beta_eff)
    n_products = len(pred_da)
    util_arr = np.full(n_products, np.nan) if util is None else np.asarray(util, dtype=float)
    pg_arr = np.full(n_products, np.nan) if pregate_sp is None else np.asarray(pregate_sp, dtype=float)

    # Back-load passive 180 MW rungs to reduce quadratic self-impact on noisy hours.
    passive_buy_w = WEIGHTS_BACK if buy_cap >= 100.0 else WEIGHTS_EQUAL
    passive_sell_w = WEIGHTS_BACK if sell_cap >= 100.0 else WEIGHTS_EQUAL
    passive_buy_vols = _split_weighted_mw(buy_cap, passive_buy_w, max_rows)
    passive_sell_vols = _split_weighted_mw(sell_cap, passive_sell_w, max_rows)
    front_buy_vols = _split_weighted_mw(buy_cap, WEIGHTS_FRONT, max_rows)
    front_sell_vols = _split_weighted_mw(sell_cap, WEIGHTS_FRONT, max_rows)
    back_buy_vols = _split_weighted_mw(buy_cap, WEIGHTS_BACK, max_rows)
    back_sell_vols = _split_weighted_mw(sell_cap, WEIGHTS_BACK, max_rows)

    orders: list[Order] = []
    for delivery, c_hat, s_hat, u, pg in zip(brief["products"], pred_da, pred_sp, util_arr, pg_arr, strict=True):
        if not (np.isfinite(c_hat) and np.isfinite(s_hat)):
            continue
        p_be = float(c_hat + np.clip(s_hat / denom, -config.reach_cap, config.reach_cap))
        lam = _regime_lambda(float(u))
        k_base = lam * (2.0 * (1.0 + IMPACT_BETA) / denom - 1.0)

        trend_aligned = (
            np.isfinite(pg)
            and abs(pg) >= config.trend_pregate_min
            and abs(s_hat) >= config.trend_spread_min
            and (pg * s_hat) > 0.0
        )
        high_conviction = abs(s_hat) >= config.conviction_threshold
        attack_dir = (1 if s_hat > 0.0 else -1) if (trend_aligned or high_conviction) else 0

        utc_hour = pd.Timestamp(delivery).tz_convert("UTC").hour
        midday_sell_extra = (
            config.midday_sell_pullback
            if (10 <= utc_hour <= 15 and not (attack_dir == -1 and high_conviction))
            else 0.0
        )

        if attack_dir == 1:
            buy_margin, sell_margin = config.margin_attack, config.margin_passive + config.opposite_pullback
            buy_slope = k_base * config.attack_slope_scale
            sell_slope = k_base * config.passive_slope_scale
            buy_vols, sell_vols = front_buy_vols, back_sell_vols
        elif attack_dir == -1:
            buy_margin, sell_margin = config.margin_passive + config.opposite_pullback, config.margin_attack
            buy_slope = k_base * config.passive_slope_scale
            sell_slope = k_base * config.attack_slope_scale
            buy_vols, sell_vols = back_buy_vols, front_sell_vols
        else:
            buy_margin, sell_margin = config.margin_passive, config.margin_passive
            buy_slope = sell_slope = k_base * config.passive_slope_scale
            buy_vols, sell_vols = passive_buy_vols, passive_sell_vols

        sell_margin += midday_sell_extra

        if max_rows == 1:
            bid = p_be - buy_margin / denom
            ask = p_be + sell_margin / denom
            if buy_vols and buy_vols[0] >= MIN_ORDER_MW:
                orders.append(Order(delivery, "buy", float(bid), buy_vols[0]))
            if sell_vols and sell_vols[0] >= MIN_ORDER_MW:
                orders.append(Order(delivery, "sell", float(ask), sell_vols[0]))
            continue

        base_buy_hs = buy_margin / denom
        cum_b = 0.0
        for vol in buy_vols:
            if vol >= MIN_ORDER_MW:
                q_mid = cum_b + 0.5 * vol
                orders.append(Order(delivery, "buy", float(p_be - base_buy_hs - buy_slope * q_mid), vol))
                cum_b += vol

        base_sell_hs = sell_margin / denom
        cum_s = 0.0
        for vol in sell_vols:
            if vol >= MIN_ORDER_MW:
                q_mid = cum_s + 0.5 * vol
                orders.append(Order(delivery, "sell", float(p_be + base_sell_hs + sell_slope * q_mid), vol))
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
    config: AggressiveConfig = AggressiveConfig(),
) -> list[Order]:
    """Build a complete validated aggressive book from a fitted FairValueModel and round brief."""
    outlook = indexed(pd.DataFrame(brief["outlook"])).reindex(brief["products"])
    outlook = attach_commodities(outlook, commodities)
    outlook = attach_revisions(outlook, revisions)
    pred_da, pred_sp, util = predict_components(model, outlook, history_context=history_context)
    pregate_sp = compute_pregate_spread(brief["products"], history_context)
    return list(
        build_aggressive_orders(
            brief,
            pred_da,
            pred_sp,
            util,
            pregate_sp=pregate_sp,
            cap_fraction=cap_fraction,
            config=config,
        )
    )


def replay(
    history: pd.DataFrame,
    commodities: pd.DataFrame | None = None,
    revisions: pd.DataFrame | None = None,
    *,
    config: AggressiveConfig = AggressiveConfig(),
) -> None:
    """Replay archived gate outlooks at 60 MW and 180 MW, reporting gross, FB1x and stressed P&L."""
    full = attach_revisions(attach_commodities(history, commodities), revisions)
    caps_60mw = dict(
        price_floor_eur_mwh=-500.0, price_cap_eur_mwh=1200.0,
        max_orders_per_side_per_product=10, max_buy_mw_per_product=60.0, max_sell_mw_per_product=60.0,
    )
    caps_180mw = dict(
        price_floor_eur_mwh=-500.0, price_cap_eur_mwh=1200.0,
        max_orders_per_side_per_product=10, max_buy_mw_per_product=180.0, max_sell_mw_per_product=180.0,
    )
    labels = full.dropna(subset=[CLEAR, SETTLE])
    for start, end in [("2024-01-01", "2024-07-01"), ("2024-07-01", "2025-01-01")]:
        future = labels.loc[(labels.index >= start) & (labels.index < end)]
        gate = pd.Timestamp(start, tz="UTC") - pd.Timedelta(hours=12)
        train = labels.loc[labels.index + pd.Timedelta(hours=1) <= gate]
        model = fit_settlement(train)
        pred_da, pred_sp, util = predict_components(model, future, history_context=labels)
        pregate_sp = compute_pregate_spread(future.index, labels)
        sp_actual = future[SETTLE] - future[CLEAR]
        print(
            f"\n{start} to {end} exclusive | train={len(train)} scored={len(future)} | "
            f"DA_MAE={np.abs(future[CLEAR] - pred_da).mean():.2f} "
            f"corr(sp)={np.corrcoef(pred_sp, sp_actual)[0, 1]:+.3f}"
        )
        for name, caps in [("aggr_60mw", caps_60mw), ("aggr_180mw", caps_180mw)]:
            brief = {"products": future.index, "order_constraints": caps}
            orders = build_aggressive_orders(brief, pred_da, pred_sp, util, pregate_sp=pregate_sp, config=config)
            filled, stressed = _replay_fills(orders, future[CLEAR])
            # Approximate own settlement feedback (-SETTLE_FEEDBACK * filled^2) on top of fixed-curve fills.
            hourly_fb1 = filled * sp_actual - SETTLE_FEEDBACK * (filled ** 2)
            daily = hourly_fb1.resample("D").sum()
            months = daily.resample("MS").sum()
            stressed_pnl = (stressed * sp_actual - 5.0 * stressed.abs()).sum()
            hit = ((filled * sp_actual)[filled != 0] > 0).mean() * 100.0 if (filled != 0).any() else 0.0
            print(
                f"  {name:11} fb1x {daily.sum():11.0f} EUR  {filled.abs().sum():8.0f} MWh  "
                f"hit {hit:4.1f}%  worst {daily.min():9.0f}  pos_d {(daily > 0).sum()}/{len(daily)}  "
                f"pos_m {(months > 0).sum()}/{len(months)}  stressed {stressed_pnl:11.0f}"
            )


def main() -> None:
    """Replay the verified archive or print a read-only candidate aggressive book for the open round."""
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
    print(
        f"Preview Aggressive, round {current['id']}, deadline {current['submission_deadline']}, "
        f"{len(orders)} orders, caps={brief['order_constraints']}"
    )
    for order in orders:
        print(
            f"{order.delivery_utc.isoformat()} {order.side:4} {order.volume_mw:g} MW "
            f"limit {order.price_eur_mwh:.4f} EUR/MWh"
        )


if __name__ == "__main__":
    main()
