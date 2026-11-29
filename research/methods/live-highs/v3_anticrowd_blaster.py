"""V3 Anti-Crowd Convex Blaster (180 MW Phase 4 High-Risk Podium-Chase Strategy, branch 'tomek').

Combines:
1. Fast-adapting trailing EWMA within-day non-physical spread residual (`dev_h = resid_h - day_mean`, HL=6d)
   borrowing the proven marketable 1-rung execution from `resid_block.py` (zero passive adverse selection).
2. Daily-level non-physical residual momentum (`w_lvl * clip(S_level_resid, +-12)`) — breaks day-neutrality
   when rivals are collectively biased long/short across multiple days.
3. Optional V3 / public-forecast crowd-fade (`-w_fade * clip(S_pub(h), +-20)`): fades the over-crowded public
   signal that moves settlement against rivals at 180 MW (parts180.py: -0.48 correlation with rival residual).
4. Convex full-180 MW power sizing:
       target_mw(h) = clip(sign(E_h) * C_eff * max(0, |E_h| - tau)^p, -cap, +cap)
   with deadzone tau=3.0 EUR/MWh (0 MW on noise -> zero self-impact bleed) and p=1.30 (full 180 MW on high edge).
5. Hot-Hand / Fast Re-Adapt throttle based on rolling 15-day realized PnL (1.30x press when hot, 0.55x + HL=4d
   when rivals shift, hard kill-switch to parked if 30d PnL < -350k EUR).

Modes:
  python v3_anticrowd_blaster.py backtest                # Walk-forward on live Mac ledger.sqlite3 (>= 2026-11-23)
  python v3_anticrowd_blaster.py show [C CAP HL]         # Print live 24h MW targets from ledger.sqlite3
  python v3_anticrowd_blaster.py install [C CAP HL]      # Atomically write 180 MW entry into ladder.json
  python v3_anticrowd_blaster.py loop [C CAP HL SEC]     # Refresh ladder.json every SEC seconds w/ kill-switch
  python v3_anticrowd_blaster.py offline-test            # Walk-forward sanity test on local 2025 live snapshots
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys
import time
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

STATE = Path.home() / ".local/state/sfhackathon"
LEDGER = STATE / "live/ledger.sqlite3"
WORK = STATE / "research/live-highs"

# Physical balancing-law slopes identified on 180 MW live rounds (crowd_profile.py)
B_R, B_T = 0.0178, -0.0095
FB = 0.01843  # EUR/MWh settlement feedback per net MW
W_DA = np.array([0.665, 0.212, 0.053, 0.070])
S_DA = np.array([0.368, 0.070, 0.374, 0.188])

PARK, SHIFT, SIDE_CAP = 400.0, 40.2, 180.0
START_180 = pd.Timestamp("2026-11-23", tz="UTC")

# Default V3 Anti-Crowd Convex Blaster parameters
DEFAULT_C = 20.0
DEFAULT_CAP = 180.0
DEFAULT_HL = 6.0
DEFAULT_TAU = 3.0
DEFAULT_POWER = 1.30
DEFAULT_W_LVL = 0.35
DEFAULT_W_FADE = 0.35


def load_residual_frame(ledger_path: Path = LEDGER) -> pd.DataFrame:
    """Load strictly settled live hours from SQLite ledger and split spread into physical + residual."""
    db = sqlite3.connect(f"{ledger_path.as_uri()}?mode=ro", uri=True)
    m = pd.read_sql(
        "SELECT delivery_utc, day_ahead, settlement, demand_mw, wind_mw, solar_mw, "
        "thermal_available_mw, outlook_json "
        "FROM live_market WHERE realised_available=1 AND voided_by IS NULL ORDER BY delivery_utc",
        db,
    )
    m["t"] = pd.to_datetime(m.delivery_utc, utc=True)
    m = m.set_index("t")
    o = pd.DataFrame([json.loads(j) for j in m.outlook_json], index=m.index)
    return _compute_residuals(m, o)


def _compute_residuals(m: pd.DataFrame, o: pd.DataFrame) -> pd.DataFrame:
    """Compute spread, physical balancing component, and non-physical crowd residual."""
    da_col = "day_ahead" if "day_ahead" in m.columns else "day_ahead_price_eur_mwh"
    st_col = "settlement" if "settlement" in m.columns else "realised_price_eur_mwh"
    l_mean = o[[f"load_forecaster_{i}" for i in range(1, 5)]].astype(float).mean(axis=1)
    w_da = o[[f"wind_forecaster_{i}" for i in range(1, 5)]].to_numpy(dtype=float) @ W_DA
    s_da = o[[f"solar_forecaster_{i}" for i in range(1, 5)]].to_numpy(dtype=float) @ S_DA
    eR = (pd.to_numeric(m["demand_mw"], errors="coerce") - l_mean) \
        - (pd.to_numeric(m["wind_mw"], errors="coerce") - w_da) \
        - (pd.to_numeric(m["solar_mw"], errors="coerce") - s_da)
    eT = pd.to_numeric(m["thermal_available_mw"], errors="coerce") - pd.to_numeric(o["thermal_announced_mw"], errors="coerce")
    out = pd.DataFrame(
        {
            "spread": pd.to_numeric(m[st_col], errors="coerce") - pd.to_numeric(m[da_col], errors="coerce"),
            "phys": B_R * eR + B_T * eT,
            "da": pd.to_numeric(m[da_col], errors="coerce"),
            "settle": pd.to_numeric(m[st_col], errors="coerce"),
        },
        index=m.index,
    )
    out["resid"] = out["spread"] - out["phys"]
    return out.dropna(subset=["spread", "phys", "resid"])


def convex_size(edge: np.ndarray, *, c: float, cap: float, tau: float = DEFAULT_TAU, power: float = DEFAULT_POWER) -> np.ndarray:
    """Convex deadzone power sizing: 0 MW inside +-tau, scaling super-linearly up to +-cap."""
    e = np.asarray(edge, dtype=float)
    mag = np.maximum(0.0, np.abs(e) - tau)
    raw = np.sign(e) * c * np.power(mag, power)
    return np.clip(np.where(np.isfinite(raw), raw, 0.0), -cap, cap)


def blaster_targets(
    R: pd.DataFrame,
    *,
    c: float = DEFAULT_C,
    cap: float = DEFAULT_CAP,
    hl: float = DEFAULT_HL,
    w_lvl: float = DEFAULT_W_LVL,
    tau: float = DEFAULT_TAU,
    power: float = DEFAULT_POWER,
    start_ts: pd.Timestamp | None = START_180,
) -> tuple[np.ndarray, np.ndarray, float, pd.Timestamp]:
    """Compute live 24h marketable MW targets using trailing EWMA within-day + daily-level residual."""
    sub = R[R.index >= start_ts] if start_ts is not None else R
    day = sub.index.normalize()
    full = sub["resid"].groupby(day).transform("size") == 24
    sub, day = sub[full], day[full]
    day_mean = sub["resid"].groupby(day).transform("mean")
    dev = sub["resid"] - day_mean

    wide = dev.groupby([day, sub.index.hour]).mean().unstack()
    prof = wide.ewm(halflife=hl, min_periods=5).mean().iloc[-1].reindex(range(24)).to_numpy(dtype=float)

    daily_resid = sub["resid"].groupby(day).mean()
    s_level = float(daily_resid.ewm(halflife=max(3.0, hl - 1.0), min_periods=5).mean().iloc[-1])
    edge = prof + w_lvl * float(np.clip(s_level, -12.0, 12.0))
    n = convex_size(edge, c=c, cap=cap, tau=tau, power=power)
    return n, prof, s_level, wide.index[-1]


def entry_from_targets(n: np.ndarray, note: dict) -> dict:
    """Build release-194d353 compatible ladder.json '180' entry: 1 marketable rung per hour, rest parked at 400."""
    entry = {
        "buy_offsets": [PARK],
        "buy_weights": [1.0],
        "sell_offsets": [PARK],
        "sell_weights": [1.0],
        "center_shift": 0.0,
        "shape_b": 0.0,
        "net_lean_c": 0.0,
        "hour_overrides": [],
        "tilt": {"k": 3.0, "clip": SHIFT / 3.0, "intercept": 0.0, "features": {}},
        "note": note,
    }
    for h in range(24):
        mw = float(abs(n[h]))
        entry["tilt"]["features"][f"h{h}"] = [0.0, 1.0, 0.0 if mw < 1.0 else float(np.sign(n[h])) * 100.0]
        if mw >= 1.0:
            side = "buy" if n[h] > 0 else "sell"
            share = min(1.0, mw / SIDE_CAP)
            entry["hour_overrides"].append(
                {"hours": [h], f"{side}_offsets": [1.0, PARK], f"{side}_weights": [share, 1.0 - share]}
            )
    return entry


def install_profile(n: np.ndarray, note: dict) -> None:
    """Atomically install the 180 MW entry into ~/.local/state/sfhackathon/live/ladder.json."""
    target = STATE / "live/ladder.json"
    profile = json.loads(target.read_text()) if target.exists() else {}
    profile["180"] = entry_from_targets(n, note)
    tmp = target.with_suffix(".next")
    tmp.write_text(json.dumps(profile))
    tmp.replace(target)
    if WORK.exists():
        with (WORK / "ladder-history.jsonl").open("a") as log:
            log.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "profile": {"180": profile["180"]}}) + "\n")


def recent_pnl(days: int = 15, ledger_path: Path = LEDGER) -> tuple[float, int]:
    """Sum official released PnL over the latest `days` settled marketable-block books."""
    db = sqlite3.connect(f"{ledger_path.as_uri()}?mode=ro", uri=True)
    rows = db.execute(
        "SELECT json_extract(s.data,'$.score.released_pnl_eur') "
        "FROM rounds r JOIN results s USING(round_id) "
        "WHERE s.complete=1 AND json_array_length(json_extract(r.payload,'$.orders')) < 100 "
        "ORDER BY r.rowid DESC LIMIT ?",
        (days,),
    ).fetchall()
    vals = [float(v[0]) for v in rows if v[0] is not None]
    return float(sum(vals)), len(vals)


def walkforward_eval(
    R: pd.DataFrame,
    *,
    label: str,
    c: float,
    cap: float,
    hl: float,
    w_lvl: float,
    tau: float,
    power: float,
    lag_days: int = 2,
    start_ts: pd.Timestamp | None = None,
    use_hot_hand: bool = False,
    s_pub: pd.Series | None = None,
    w_fade: float = 0.0,
) -> pd.Series:
    """Strictly PIT walk-forward evaluation (day D uses only settled days <= D - lag_days)."""
    day = R.index.normalize()
    dev = R["resid"] - R["resid"].groupby(day).transform("mean")
    wide = dev.groupby([day, R.index.hour]).mean().unstack()
    cal = pd.date_range(wide.index.min(), wide.index.max(), freq="D")

    prof_df = wide.reindex(cal).ewm(halflife=hl, min_periods=5, ignore_na=True).mean().shift(lag_days)
    prof_fast = wide.reindex(cal).ewm(halflife=4.0, min_periods=4, ignore_na=True).mean().shift(lag_days)
    lvl_ser = R["resid"].groupby(day).mean().reindex(cal).ewm(halflife=max(3.0, hl - 1.0), min_periods=5, ignore_na=True).mean().shift(lag_days)

    eval_days = wide.index if start_ts is None else wide.index[wide.index >= start_ts]
    daily_fb1, daily_fb2 = [], []
    net_all = []
    hist_pnl: list[float] = []

    for d in eval_days:
        if d not in prof_df.index or prof_df.loc[d].isna().all():
            continue
        c_eff = c
        use_fast = False
        if use_hot_hand and len(hist_pnl) >= 15:
            p15 = sum(hist_pnl[-15:])
            if p15 > 80_000.0:
                c_eff = c * 1.30
            elif p15 < -100_000.0:
                c_eff = c * 0.55
                use_fast = True

        p_vec = (prof_fast.loc[d] if use_fast else prof_df.loc[d]).reindex(range(24)).to_numpy(dtype=float)
        lvl_val = float(lvl_ser.loc[d]) if np.isfinite(lvl_ser.loc[d]) else 0.0
        sub = R[day == d]
        hrs = sub.index.hour.to_numpy()
        edge = p_vec[hrs] + w_lvl * float(np.clip(lvl_val, -12.0, 12.0))
        if s_pub is not None and w_fade > 0.0:
            sp_h = s_pub.reindex(sub.index).fillna(0.0).to_numpy(dtype=float)
            edge = edge - w_fade * np.clip(sp_h, -20.0, 20.0)

        net = convex_size(edge, c=c_eff, cap=cap, tau=tau, power=power)
        sp_obs = sub["spread"].to_numpy(dtype=float)
        p_fb1 = float(np.sum(net * (sp_obs - FB * net)))
        p_fb2 = float(np.sum(net * (sp_obs - 2.0 * FB * net)))
        daily_fb1.append((d, p_fb1))
        daily_fb2.append((d, p_fb2))
        net_all.append(np.abs(net).mean())
        hist_pnl.append(p_fb1)

    s1 = pd.Series({d: v for d, v in daily_fb1})
    s2 = pd.Series({d: v for d, v in daily_fb2})
    if s1.empty:
        print(f"{label:42} NO VALID DAYS")
        return s1
    t = float(s1.mean() / (s1.std(ddof=1) / np.sqrt(len(s1)))) if s1.std() > 0 else 0.0
    last20 = float(s1.iloc[-20:].sum()) if len(s1) >= 20 else float(s1.sum())
    print(
        f"{label:42} {len(s1):3d}d | FB1 {s1.sum()/1e3:>+7,.0f}k ({s1.mean()/1e3:>+5.1f}k/d) "
        f"FB2 {s2.sum()/1e3:>+7,.0f}k | t {t:+.2f} | WD {s1.min()/1e3:>+5.0f}k | "
        f"last20 {last20/1e3:>+6.0f}k | |MW| {np.mean(net_all):5.1f}"
    )
    return s1


def run_offline_test() -> None:
    """Run offline walk-forward test on local 2025 live snapshots (with & without synthetic 180 MW crowding)."""
    repo = Path(__file__).resolve().parents[3]
    snap = repo / "research/fresh_market_20261128/snapshots/live_market.parquet"
    lm = pd.read_parquet(snap)
    lm.index = pd.to_datetime(lm.index, utc=True)
    R = _compute_residuals(lm, lm)

    # Also test using cached walk-forward V3 public spread if present
    wf_path = Path("/tmp/sf_eval_cache/wf_preds.parquet")
    s_pub = None
    if wf_path.exists():
        wf = pd.read_parquet(wf_path)
        s_pub = wf["v3_sp"].reindex(R.index)

    print("=" * 118)
    print(f"OFFLINE WALK-FORWARD SANITY TEST — 2025 LIVE SNAPSHOT ({R.index.normalize().nunique()}d: {R.index.min().date()} -> {R.index.max().date()})")
    print("=" * 118)
    print("\n[A] As-recorded 2025 live spread (20 MW era — low crowd distortion):")
    walkforward_eval(R, label="0_resid_block_base (c=15,hl=10,p=1)", c=15, cap=180, hl=10, w_lvl=0.0, tau=3.0, power=1.0)
    walkforward_eval(R, label="1_Blaster_ZeroEdit (c=20,hl=6,lvl=.35)", c=20, cap=180, hl=6, w_lvl=0.35, tau=3.0, power=1.30)
    walkforward_eval(R, label="2_Blaster_HotHand (c=20,hl=6,lvl=.35)", c=20, cap=180, hl=6, w_lvl=0.35, tau=3.0, power=1.30, use_hot_hand=True)
    if s_pub is not None:
        walkforward_eval(R, label="3_Blaster_FullFade (w_fade=0.35)", c=20, cap=180, hl=6, w_lvl=0.35, tau=3.0, power=1.30, use_hot_hand=True, s_pub=s_pub, w_fade=0.35)

    # Stress simulation: inject observed 180 MW crowding regime (-18 EUR midday residual + -0.45*V3_pub crowd overshoot)
    R_crowd = R.copy()
    hrs = R_crowd.index.hour
    midday_crowd = np.where((hrs >= 9) & (hrs <= 15), -18.0, 6.5)
    pub_crowd = -0.45 * np.clip(s_pub.fillna(0.0).to_numpy(dtype=float), -25.0, 25.0) if s_pub is not None else 0.0
    R_crowd["spread"] = R_crowd["spread"] + midday_crowd + pub_crowd
    R_crowd["resid"] = R_crowd["spread"] - R_crowd["phys"]

    print("\n[B] Synthetic 180 MW Crowding Stress (-18 EUR midday crowd + -0.45*V3_pub rival overshoot):")
    walkforward_eval(R_crowd, label="0_resid_block_base (c=15,hl=10,p=1)", c=15, cap=180, hl=10, w_lvl=0.0, tau=3.0, power=1.0)
    walkforward_eval(R_crowd, label="1_Blaster_ZeroEdit (c=20,hl=6,lvl=.35)", c=20, cap=180, hl=6, w_lvl=0.35, tau=3.0, power=1.30)
    walkforward_eval(R_crowd, label="2_Blaster_HotHand (c=20,hl=6,lvl=.35)", c=20, cap=180, hl=6, w_lvl=0.35, tau=3.0, power=1.30, use_hot_hand=True)
    if s_pub is not None:
        walkforward_eval(R_crowd, label="3_Blaster_FullFade (w_fade=0.35)", c=20, cap=180, hl=6, w_lvl=0.35, tau=3.0, power=1.30, use_hot_hand=True, s_pub=s_pub, w_fade=0.35)
        walkforward_eval(R_crowd, label="4_Blaster_FullFade_Agg (w_fade=0.55)", c=22, cap=180, hl=6, w_lvl=0.35, tau=3.0, power=1.30, use_hot_hand=True, s_pub=s_pub, w_fade=0.55)


def run_live_backtest() -> None:
    """Walk-forward backtest on the live Mac's settled 180 MW days in ledger.sqlite3."""
    R = load_residual_frame()
    print("=" * 118)
    print(f"LIVE 180 MW LEDGER WALK-FORWARD ({R[R.index >= START_180].index.normalize().nunique()} days since {START_180.date()})")
    print("=" * 118)
    start_eval = START_180 + pd.Timedelta(days=10)
    walkforward_eval(R, label="0_resid_block_live (c=15,hl=10,p=1)", c=15, cap=180, hl=10, w_lvl=0.0, tau=3.0, power=1.0, start_ts=start_eval)
    walkforward_eval(R, label="1_Blaster_day_neut (c=20,hl=6,p=1.3)", c=20, cap=180, hl=6, w_lvl=0.0, tau=3.0, power=1.30, start_ts=start_eval)
    walkforward_eval(R, label="2_Blaster_lvl35 (c=20,hl=6,p=1.3)", c=20, cap=180, hl=6, w_lvl=0.35, tau=3.0, power=1.30, start_ts=start_eval)
    walkforward_eval(R, label="3_Blaster_lvl55 (c=22,hl=6,p=1.3)", c=22, cap=180, hl=6, w_lvl=0.55, tau=3.0, power=1.30, start_ts=start_eval)
    walkforward_eval(R, label="4_Blaster_HotHand (c=20,hl=6,lvl=.35)", c=20, cap=180, hl=6, w_lvl=0.35, tau=3.0, power=1.30, start_ts=start_eval, use_hot_hand=True)


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "offline-test"
    if mode == "offline-test":
        run_offline_test()
        return
    if mode == "backtest":
        run_live_backtest()
        return

    args = sys.argv[2:]
    c = float(args[0]) if len(args) > 0 else DEFAULT_C
    cap = float(args[1]) if len(args) > 1 else DEFAULT_CAP
    hl = float(args[2]) if len(args) > 2 else DEFAULT_HL
    w_lvl = float(args[3]) if len(args) > 3 else DEFAULT_W_LVL

    if mode in ("show", "install"):
        R = load_residual_frame()
        n, prof, s_lvl, last = blaster_targets(R, c=c, cap=cap, hl=hl, w_lvl=w_lvl)
        print(f"Blaster through {last.date()} | s_level={s_lvl:+.1f} EUR | sum_mw={n.sum():+.0f} | mean|mw|={np.abs(n).mean():.1f}")
        print("profile (EUR):", " ".join(f"{v:+.0f}" for v in prof))
        print("targets (MW) :", " ".join(f"{v:+.0f}" for v in n))
        if mode == "install":
            note = {"kind": "v3_anticrowd_blaster", "c": c, "cap": cap, "hl": hl, "w_lvl": w_lvl, "through": str(last.date())}
            install_profile(n, note)
            print("installed to ladder.json")
    elif mode == "loop":
        every = float(args[4]) if len(args) > 4 else 60.0
        while True:
            try:
                p30, n30 = recent_pnl(30)
                if n30 >= 30 and p30 < -350_000.0:
                    install_profile(np.zeros(24), {"kind": "parked", "reason": f"30d kill-switch {p30:,.0f} EUR"})
                    print(datetime.now(timezone.utc).isoformat(timespec="seconds"), f"KILL SWITCH: 30d PnL {p30:,.0f} EUR", flush=True)
                    break
                p15, n15 = recent_pnl(15)
                c_eff, hl_eff = c, hl
                if n15 >= 15 and p15 > 80_000.0:
                    c_eff = c * 1.30
                elif n15 >= 15 and p15 < -100_000.0:
                    c_eff, hl_eff = c * 0.55, 4.0
                R = load_residual_frame()
                n, prof, s_lvl, last = blaster_targets(R, c=c_eff, cap=cap, hl=hl_eff, w_lvl=w_lvl)
                if np.isfinite(n).all() and np.abs(n).max() <= SIDE_CAP and np.abs(n).sum() > 0:
                    note = {"kind": "v3_anticrowd_blaster", "c": c_eff, "cap": cap, "hl": hl_eff, "w_lvl": w_lvl,
                            "s_level": round(s_lvl, 2), "p15": round(p15, 0), "through": str(last.date())}
                    install_profile(n, note)
                    print(datetime.now(timezone.utc).isoformat(timespec="seconds"),
                          f"through {last.date()} c={c_eff:.1f} hl={hl_eff:.0f} p15={p15/1e3:+.0f}k s_lvl={s_lvl:+.1f} "
                          f"sum={n.sum():+.0f} MW", flush=True)
            except Exception as err:
                print(datetime.now(timezone.utc).isoformat(timespec="seconds"), "skip:", repr(err)[:200], flush=True)
            time.sleep(every)


if __name__ == "__main__":
    main()
