"""Pudzian 180 MW Orthogonal Bazooka — Live Mac Diagnostic, 180 MW Backtest & Hot-Reload CLI.

Companion script for the live trading Mac (where ~/.local/state/sfhackathon/live/ledger.sqlite3 lives)
AND offline end-to-end validation of `sfhackathon.pudzian_bazooka` + `sfhackathon.strategy`.

Commands (always run with OMP_NUM_THREADS=1 nice -n 19 to avoid blocking the live writer!):
  OMP_NUM_THREADS=1 nice -n 19 uv run python research/methods/live-highs/pudzian_bazooka_live.py offline-check
  OMP_NUM_THREADS=1 nice -n 19 uv run python research/methods/live-highs/pudzian_bazooka_live.py diagnose
  OMP_NUM_THREADS=1 nice -n 19 uv run python research/methods/live-highs/pudzian_bazooka_live.py backtest
  OMP_NUM_THREADS=1 nice -n 19 uv run python research/methods/live-highs/pudzian_bazooka_live.py show
  OMP_NUM_THREADS=1 nice -n 19 uv run python research/methods/live-highs/pudzian_bazooka_live.py install
  OMP_NUM_THREADS=1 nice -n 19 uv run python research/methods/live-highs/pudzian_bazooka_live.py loop [SEC]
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

REPO = Path(__file__).resolve().parents[3]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import pudzian_bazooka as pb

STATE = Path.home() / ".local/state/sfhackathon"
LEDGER = STATE / "live/ledger.sqlite3"
WORK = STATE / "research/live-highs"
CURVES = WORK / "curves"
START_180 = pd.Timestamp("2026-11-23", tz="UTC")
PARK, SHIFT, SIDE_CAP = 400.0, 40.2, 180.0
FB1, FB2 = 0.01843, 2.0 * 0.01843


def load_live_market_frame(ledger_path: Path = LEDGER) -> pd.DataFrame:
    """Load all settled live_market rows from ledger.sqlite3 into strategy-compatible DataFrame."""
    if not ledger_path.exists():
        raise FileNotFoundError(
            f"Live ledger not found at {ledger_path}. Run on the live Mac or use `offline-check`."
        )
    db = sqlite3.connect(f"{ledger_path.as_uri()}?mode=ro", uri=True)
    m = pd.read_sql(
        "SELECT delivery_utc, day_ahead, settlement, demand_mw, wind_mw, solar_mw, "
        "thermal_available_mw, outlook_json "
        "FROM live_market WHERE realised_available=1 AND voided_by IS NULL ORDER BY delivery_utc",
        db,
    )
    idx = pd.DatetimeIndex(pd.to_datetime(m["delivery_utc"], utc=True))
    o = pd.DataFrame([json.loads(j) for j in m["outlook_json"]], index=idx).drop(
        columns=["delivery_utc"], errors="ignore"
    )
    o[pb.CLEAR] = pd.to_numeric(m["day_ahead"].to_numpy(), errors="coerce")
    o[pb.SETTLE] = pd.to_numeric(m["settlement"].to_numpy(), errors="coerce")
    for col in ("demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"):
        o[col] = pd.to_numeric(m[col].to_numpy(), errors="coerce")

    # Attach live_revisions if present in SQLite
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    if "live_revisions" in tables:
        revs = db.execute("SELECT delivery_utc, rev_json FROM live_revisions").fetchall()
        if revs:
            recs = [{**json.loads(js), "delivery_utc": ts} for ts, js in revs]
            rdf = pd.DataFrame(recs)
            rdf["delivery_utc"] = pd.to_datetime(rdf["delivery_utc"], utc=True)
            rdf = rdf.drop_duplicates("delivery_utc", keep="last").set_index("delivery_utc")
            for c in rdf.columns:
                o[c] = rdf[c].reindex(o.index).to_numpy(float)
    db.close()
    return o[~o.index.duplicated(keep="last")].sort_index()


def run_diagnose() -> None:
    """Stage 1 live Mac diagnostic on real 180 MW rounds in ledger.sqlite3."""
    df = load_live_market_frame()
    d180 = df[df.index >= START_180].copy()
    da_l, da_w, da_s = pb._da_mix(d180)
    eR = (d180["demand_mw"] - da_l) - (d180["wind_mw"] - da_w) - (d180["solar_mw"] - da_s)
    eT = d180["thermal_available_mw"] - d180["thermal_announced_mw"]
    d180["spread"] = d180[pb.SETTLE] - d180[pb.CLEAR]
    d180["phys"] = pb.B_R * eR + pb.B_T * eT
    d180["resid"] = d180["spread"] - d180["phys"]

    days = d180.index.normalize().unique()
    print("=" * 110)
    print(f"PUDZIAN LIVE 180 MW DIAGNOSTIC — {len(days)} settled days ({days.min().date()} .. {days.max().date()})")
    print("=" * 110)
    for label, sub in [("All 180 MW", d180), ("Last 30d", d180[d180.index >= days.max() - pd.Timedelta(days=29)]),
                       ("Last 14d", d180[d180.index >= days.max() - pd.Timedelta(days=13)])]:
        print(f"  {label:12}: mean_sp={sub.spread.mean():+6.1f} | mean|sp|={sub.spread.abs().mean():5.1f} | "
              f"mean_phys={sub.phys.mean():+6.1f} | mean_resid={sub.resid.mean():+6.1f} | sd_resid={sub.resid.std():5.1f}")

    # Actual bot PnL over last 14d / 30d from ledger rounds/results
    db = sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True)
    rows = db.execute(
        "SELECT substr(json_extract(r.payload,'$.orders[0].delivery_utc'),1,10) AS d, "
        "json_extract(s.data,'$.score.released_pnl_eur') AS pnl, "
        "json_array_length(json_extract(r.payload,'$.orders')) AS nrows "
        "FROM rounds r JOIN results s USING(round_id) "
        "WHERE s.complete=1 AND substr(json_extract(r.payload,'$.orders[0].delivery_utc'),1,10) >= '2026-11-23' "
        "ORDER BY r.rowid"
    ).fetchall()
    db.close()
    if rows:
        rdf = pd.DataFrame(rows, columns=["day", "pnl", "nrows"]).dropna()
        print(f"\nActual bot 180 MW ledger ({len(rdf)} rounds): total={rdf.pnl.sum()/1e3:+,.0f}k | "
              f"last30={rdf.pnl.iloc[-30:].sum()/1e3:+,.0f}k | last14={rdf.pnl.iloc[-14:].sum()/1e3:+,.0f}k | "
              f"worst={rdf.pnl.min()/1e3:+,.0f}k | p95={rdf.pnl.quantile(0.95)/1e3:+,.0f}k")
        print("Last 14d actual PnL (k):", " ".join(f"{v/1e3:+.0f}" for v in rdf.pnl.iloc[-14:]))

    # Hourly within-day residual profile (last 21d)
    last21 = d180[d180.index >= days.max() - pd.Timedelta(days=20)]
    dev21 = last21["resid"] - last21["resid"].groupby(last21.index.normalize()).transform("mean")
    hm21 = dev21.groupby(last21.index.hour).mean().reindex(range(24))
    print("\nLast 21d within-day non-physical residual by UTC hour (EUR/MWh):")
    print("  hr :", " ".join(f"{h:>4d}" for h in range(24)))
    print("  dev:", " ".join(f"{v:>+4.0f}" for v in hm21))


def run_live_backtest() -> None:
    """Stage 2 strict walk-forward 180 MW benchmark directly on real 2026-2027 ledger.sqlite3!"""
    df = load_live_market_frame()
    d180 = df[df.index >= START_180].copy()
    days = sorted(d180.index.normalize().unique())
    if len(days) < 25:
        raise SystemExit(f"Need at least 25 settled 180 MW days, found {len(days)}.")

    # Expanding monthly walk-forward fit of Pudzian physics (strictly <= month_start - 1d!)
    eval_months = sorted(d180.index.to_period("M").unique())
    parts = []
    for m in eval_months:
        start = pd.Timestamp(f"{m}-01", tz="UTC")
        end = start + pd.offsets.MonthBegin(1)
        tr = df[df.index < start - pd.Timedelta(days=1)]
        te = d180[(d180.index >= start) & (d180.index < end)]
        if len(tr) < 1000 or te.empty:
            continue
        model = pb.fit_pudzian_bazooka(tr)
        edge, p_pudz, tail_m, diag = pb.predict_pudzian_edge(model, te, history_context=df)
        diag["spread"] = (te[pb.SETTLE] - te[pb.CLEAR]).to_numpy(float)
        parts.append(diag)

    E = pd.concat(parts).sort_index()
    day = E.index.normalize()
    day_sp = E["spread"].groupby(day).mean()

    print("=" * 150)
    print(f"PUDZIAN LIVE 180 MW WALK-FORWARD BENCHMARK ({len(day_sp)} days: {day_sp.index.min().date()} .. {day_sp.index.max().date()})")
    print(f"OOS corr on 180 MW: S_pub={np.corrcoef(E.s_pub, E.spread)[0,1]:+.3f} | "
          f"P_pudzian={np.corrcoef(E.p_pudzian, E.spread)[0,1]:+.3f} | "
          f"TwoPart_Edge={np.corrcoef(E.edge, E.spread)[0,1]:+.3f} | last g_pub={E.g_pub.iloc[-1]:+.2f}")
    print("=" * 150)
    hdr = (f"{'Strategy':28} | {'FB1 Total':>10} {'FB2 Total':>10} | {'Last14d':>8} {'Last30d':>8} | "
           f"{'Hossa>+10':>10} {'Flat':>9} {'Bear<-10':>10} | {'p95 Day':>8} {'WorstD':>8} {'MaxDD':>9} | {'|MW|':>5} {'MWh(k)':>6}")
    print(hdr)
    print("-" * 150)

    def grade(lbl: str, q: np.ndarray):
        sp = E["spread"].to_numpy(float)
        d1 = pd.Series(q * (sp - FB1 * q), index=E.index).groupby(day).sum()
        d2 = pd.Series(q * (sp - FB2 * q), index=E.index).groupby(day).sum()
        cum = d1.cumsum()
        maxdd = float((cum - cum.cummax()).min())
        print(
            f"{lbl:28} | {d1.sum()/1e3:>+9,.0f}k {d2.sum()/1e3:>+9,.0f}k | "
            f"{d1.iloc[-14:].sum()/1e3:>+7,.0f}k {d1.iloc[-30:].sum()/1e3:>+7,.0f}k | "
            f"{d1[day_sp > 10].sum()/1e3:>+9,.0f}k {d1[(day_sp >= -10) & (day_sp <= 10)].sum()/1e3:>+8,.0f}k "
            f"{d1[day_sp < -10].sum()/1e3:>+9,.0f}k | {d1.quantile(0.95)/1e3:>+7,.0f}k {d1.min()/1e3:>+7,.0f}k "
            f"{maxdd/1e3:>+8,.0f}k | {np.abs(q).mean():5.1f} {np.abs(q).sum()/1e3:6.0f}"
        )

    r_dev = E["r_dev"].to_numpy(float)
    util = E["util"].to_numpy(float)
    edge = E["edge"].to_numpy(float)
    tm = E["tail_mult"].to_numpy(float)

    grade("0_ResidBlock_Live (c=15)", np.where(np.abs(r_dev) < 3.0, 0.0, np.clip(15.0 * r_dev, -180, 180)))
    grade("1_Pudzian_PhysOnly (s=0.90)", pb.size_pudzian_targets(E["p_pudzian"].to_numpy(float), util, np.ones_like(tm), 180.0, s=0.90, tau=3.5, power=1.10))
    grade("2_Pudzian_Balanced (s=0.95)", pb.size_pudzian_targets(edge, util, tm, 180.0, s=0.95, tau=3.5, power=1.10))
    grade("3_Pudzian_Bazooka (s=0.82)", pb.size_pudzian_targets(edge, util, tm, 180.0, s=0.82, tau=3.5, power=1.15))
    grade("4_Pudzian_Nuclear (s=0.70)", pb.size_pudzian_targets(edge, util, tm, 180.0, s=0.70, tau=4.0, power=1.22))


def compute_hotreload_targets(df: pd.DataFrame, *, c: float = 20.0, tau: float = 3.2, power: float = 1.25) -> tuple[np.ndarray, dict]:
    """Compute 24h marketable targets for zero-restart ladder.json hot-reload (release 194d353)."""
    d180 = df[df.index >= START_180].copy()
    da_l, da_w, da_s = pb._da_mix(d180)
    eR = (d180["demand_mw"] - da_l) - (d180["wind_mw"] - da_w) - (d180["solar_mw"] - da_s)
    eT = d180["thermal_available_mw"] - d180["thermal_announced_mw"]
    resid = ((d180[pb.SETTLE] - d180[pb.CLEAR]) - (pb.B_R * eR + pb.B_T * eT)).clip(-120.0, 120.0).dropna()
    day = resid.index.normalize()
    full = resid.groupby(day).transform("size") == 24
    resid, day = resid[full], day[full]
    dev = resid - resid.groupby(day).transform("mean")
    wide = dev.groupby([day, resid.index.hour]).mean().unstack()
    prof = wide.ewm(halflife=7.0, min_periods=5).mean().iloc[-1].reindex(range(24)).to_numpy(float)
    lvl = float(resid.groupby(day).mean().ewm(halflife=6.0, min_periods=5).mean().iloc[-1])
    edge = prof + 0.30 * float(np.clip(lvl, -12.0, 12.0))
    mag = np.maximum(0.0, np.abs(edge) - tau)
    targets = np.clip(np.sign(edge) * c * np.power(mag, power), -SIDE_CAP, SIDE_CAP)
    meta = {"kind": "pudzian_bazooka_hotreload", "through": str(wide.index[-1].date()),
            "r_lvl": round(lvl, 2), "targets_mw": [round(float(v), 1) for v in targets]}
    return targets, meta


def install_ladder_json(targets: np.ndarray, note: dict) -> None:
    """Atomically write validated 180 MW Pudzian marketable entry into ladder.json."""
    assert len(targets) == 24 and np.isfinite(targets).all() and np.abs(targets).max() <= SIDE_CAP + 1e-6
    entry = {
        "buy_offsets": [PARK], "buy_weights": [1.0],
        "sell_offsets": [PARK], "sell_weights": [1.0],
        "center_shift": 0.0, "shape_b": 0.0, "net_lean_c": 0.0, "hour_overrides": [],
        "tilt": {"k": 3.0, "clip": SHIFT / 3.0, "intercept": 0.0, "features": {}},
        "note": note,
    }
    for h in range(24):
        mw = float(abs(targets[h]))
        entry["tilt"]["features"][f"h{h}"] = [0.0, 1.0, 0.0 if mw < 1.0 else float(np.sign(targets[h])) * 100.0]
        if mw >= 1.0:
            side = "buy" if targets[h] > 0 else "sell"
            share = min(1.0, mw / SIDE_CAP)
            entry["hour_overrides"].append(
                {"hours": [h], f"{side}_offsets": [1.0, PARK], f"{side}_weights": [share, 1.0 - share]}
            )
    target = STATE / "live/ladder.json"
    profile = json.loads(target.read_text()) if target.exists() else {}
    profile["180"] = entry
    tmp = target.with_suffix(".next")
    tmp.write_text(json.dumps(profile))
    tmp.replace(target)
    if WORK.exists():
        with (WORK / "ladder-history.jsonl").open("a") as log:
            log.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "profile": {"180": entry}}) + "\n")


def run_offline_check() -> None:
    """End-to-end latency, schema validation, and order sanity test on local archive + 2025 snapshot."""
    import sfhackathon.strategy as strat

    hist_dir = sorted(p for p in strat.CACHE.iterdir() if p.is_dir() and (p / "prices_hourly").exists())[-1]
    history = strat.indexed(pd.read_parquet(hist_dir / "prices_hourly"))
    commodities = strat.load_commodities(hist_dir)
    revisions = strat.load_revisions(hist_dir)
    full = strat.attach_revisions(strat.attach_commodities(history, commodities), revisions)

    t0 = time.perf_counter()
    train = full.loc[full.index < "2024-12-01"]
    model = strat.fit_settlement(train)
    t_fit = time.perf_counter() - t0
    print(f"[offline-check] fit_settlement ({len(train)}h) completed in {t_fit:.2f}s (async background-safe)")

    # Test 10 consecutive single-day 180 MW rounds (strictly < 2s per round!)
    test_days = sorted(full.loc[full.index >= "2024-12-01"].index.normalize().unique())[:10]
    caps_180 = dict(price_floor_eur_mwh=-500.0, price_cap_eur_mwh=1200.0,
                    max_orders_per_side_per_product=10, max_buy_mw_per_product=180.0, max_sell_mw_per_product=180.0)
    latencies = []
    order_counts = []
    for d in test_days:
        day_df = full.loc[full.index.normalize() == d]
        ctx = full.loc[full.index < d - pd.Timedelta(hours=13)]  # strictly pre-gate PIT!
        outlook_rows = day_df.reset_index().to_dict(orient="records")
        brief = {"products": list(day_df.index), "outlook": outlook_rows, "order_constraints": caps_180}
        ts = time.perf_counter()
        orders = strat.plan_orders(model, brief, commodities, history_context=ctx, revisions=revisions, mode="pudzian_bazooka")
        latencies.append((time.perf_counter() - ts) * 1000.0)
        order_counts.append(len(orders))
        # Strict schema assertions
        assert len(orders) <= 24, f"Expected <= 1 directional order per hour, got {len(orders)}"
        by_prod = {}
        for o in orders:
            assert o.side in ("buy", "sell")
            assert -500.0 <= o.price_eur_mwh <= 1200.0
            assert 0.001 <= o.volume_mw <= 180.0
            assert o.delivery_utc not in by_prod, "Opposite-side order detected! Must be 0 MW passive!"
            by_prod[o.delivery_utc] = (o.side, o.volume_mw, o.price_eur_mwh)

    print(f"[offline-check] 10 rounds @ 180 MW PASSED! Latency: mean={np.mean(latencies):.1f}ms, "
          f"max={np.max(latencies):.1f}ms (budget: 2000ms) | orders/round: {order_counts}")
    print(f"[offline-check] DEFAULT_MODE = {strat.DEFAULT_MODE!r} | Zero opposite-side orders verified!")


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "offline-check"
    if cmd == "offline-check":
        run_offline_check()
    elif cmd == "diagnose":
        run_diagnose()
    elif cmd == "backtest":
        run_live_backtest()
    elif cmd in ("show", "install"):
        df = load_live_market_frame()
        targets, meta = compute_hotreload_targets(df)
        print(f"Pudzian HotReload through {meta['through']} | r_lvl={meta['r_lvl']:+.2f} | sum={targets.sum():+.0f} MW | mean|MW|={np.abs(targets).mean():.1f}")
        print("targets (MW):", " ".join(f"{v:+.0f}" for v in targets))
        if cmd == "install":
            install_ladder_json(targets, meta)
            print("Atomically installed Pudzian Bazooka entry into ladder.json!")
    elif cmd == "loop":
        sec = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0
        while True:
            try:
                db = sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True)
                rows = db.execute(
                    "SELECT json_extract(s.data,'$.score.released_pnl_eur') FROM rounds r JOIN results s USING(round_id) "
                    "WHERE s.complete=1 ORDER BY r.rowid DESC LIMIT 30"
                ).fetchall()
                db.close()
                vals = [float(v[0]) for v in rows if v[0] is not None]
                if len(vals) >= 30 and sum(vals) < -350_000.0:
                    install_ladder_json(np.zeros(24), {"kind": "parked", "reason": f"30d kill-switch {sum(vals):,.0f}"})
                    print(datetime.now(timezone.utc).isoformat(timespec="seconds"), "KILL SWITCH TRIGGERED", flush=True)
                    break
                df = load_live_market_frame()
                targets, meta = compute_hotreload_targets(df)
                install_ladder_json(targets, meta)
                print(datetime.now(timezone.utc).isoformat(timespec="seconds"), f"installed {meta['through']} mean|MW|={np.abs(targets).mean():.1f}", flush=True)
            except Exception as err:
                print(datetime.now(timezone.utc).isoformat(timespec="seconds"), "skip:", repr(err)[:200], flush=True)
            time.sleep(sec)
    else:
        raise SystemExit(f"Unknown command: {cmd}")


if __name__ == "__main__":
    main()
