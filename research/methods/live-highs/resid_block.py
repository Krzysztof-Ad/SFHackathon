"""Per-hour positions from the trailing within-day profile of the non-physical spread residual (180 MW phase).

profile_h = EWMA over fully released days (half-life HL days) of (resid_h - that day's mean resid), where
resid = spread - 0.0178 * realised residual-load error + 0.0095 * thermal gap. Target MW = clip(C * profile_h, +-CAP).
Each hour gets one marketable rung on the favoured side; the rest of the cap is parked 400 EUR away.

Usage: ./run.sh resid_block.py show [C CAP HL]       print targets
       ./run.sh resid_block.py install [C CAP HL]    write the 180 MW profile entry once
       ./run.sh resid_block.py loop [C CAP HL SEC]   reinstall every SEC seconds; parks everything if the last
                                                      40 settled days of this book lose more than 250k EUR
"""
import json, sqlite3, sys, time, warnings
from datetime import datetime, timezone
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
from harness import LEDGER, STATE, WORK
from crowd_profile import residual_frame

PARK, SHIFT, SIDE_CAP = 400.0, 40.2, 180.0
START_180 = pd.Timestamp("2026-11-23", tz="UTC")


def resid_targets(c=15.0, cap=180.0, hl=10.0, drop_below=3.0):
    """Return (24 target MW, 24 profile EUR, last full day used)."""
    R = residual_frame()
    R = R[R.index >= START_180]
    day = R.index.normalize()
    full = R.resid.groupby(day).transform("size") == 24
    R, day = R[full], day[full]
    dev = R.resid - R.resid.groupby(day).transform("mean")
    wide = dev.groupby([day, R.index.hour]).mean().unstack()
    prof = wide.ewm(halflife=hl, min_periods=7).mean().iloc[-1].reindex(range(24)).to_numpy()
    n = np.clip(c * prof, -cap, cap)
    n[np.abs(prof) < drop_below] = 0.0
    return n, prof, wide.index[-1]


def entry_from_targets(n, note):
    """Ladder-profile entry holding signed MW targets with one marketable rung per hour (others parked)."""
    entry = {"buy_offsets": [PARK], "buy_weights": [1.0], "sell_offsets": [PARK], "sell_weights": [1.0],
             "center_shift": 0.0, "shape_b": 0.0, "net_lean_c": 0.0, "hour_overrides": [],
             "tilt": {"k": 3.0, "clip": SHIFT / 3.0, "intercept": 0.0, "features": {}}, "note": note}
    for h in range(24):
        mw = float(abs(n[h]))
        entry["tilt"]["features"][f"h{h}"] = [0.0, 1.0, 0.0 if mw < 1.0 else float(np.sign(n[h])) * 100.0]
        if mw >= 1.0:
            side = "buy" if n[h] > 0 else "sell"
            share = min(1.0, mw / SIDE_CAP)
            entry["hour_overrides"].append({"hours": [h], f"{side}_offsets": [1.0, PARK], f"{side}_weights": [share, 1.0 - share]})
    return entry


def install(n, note):
    target = STATE / "live/ladder.json"
    profile = json.loads(target.read_text())
    profile["180"] = entry_from_targets(n, note)
    tmp = target.with_suffix(".next"); tmp.write_text(json.dumps(profile)); tmp.replace(target)
    with (WORK / "ladder-history.jsonl").open("a") as log:
        log.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "profile": {"180": profile["180"]}}) + "\n")


def recent_pnl(days=40):
    """Sum of our released P&L over the last `days` settled books with fewer than 100 rows (this kind of book)."""
    db = sqlite3.connect(f"{LEDGER.as_uri()}?mode=ro", uri=True)
    rows = db.execute("SELECT json_extract(s.data,'$.score.released_pnl_eur') FROM rounds r JOIN results s USING(round_id) "
                      "WHERE s.complete=1 AND json_array_length(json_extract(r.payload,'$.orders')) < 100 ORDER BY r.rowid DESC LIMIT ?", (days,)).fetchall()
    vals = [v[0] for v in rows if v[0] is not None]
    return sum(vals), len(vals)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "show"
    c, cap, hl = (float(a) for a in (sys.argv[2:5] + ["15", "180", "10"][len(sys.argv[2:5]):]))
    if mode in ("show", "install"):
        n, prof, last = resid_targets(c, cap, hl)
        print(f"profile through {last.date()} (EUR):", " ".join(f"{v:+.0f}" for v in prof))
        print("targets MW:", " ".join(f"{v:+.0f}" for v in n), "| sum", round(n.sum()), "mean abs", round(np.abs(n).mean()))
        if mode == "install":
            install(n, {"kind": "resid_block", "c": c, "cap": cap, "hl": hl, "through": str(last.date()), "targets_mw": [round(float(v), 1) for v in n]})
            print("installed")
    elif mode == "loop":
        every = float(sys.argv[5]) if len(sys.argv) > 5 else 100.0
        while True:
            try:
                total, count = recent_pnl()
                if count >= 40 and total < -250_000:
                    install(np.zeros(24), {"kind": "parked", "reason": f"last {count} days {total:,.0f} EUR"})
                    print(datetime.now(timezone.utc).isoformat(timespec="seconds"), f"KILL SWITCH: last {count} days {total:,.0f} EUR; everything parked", flush=True)
                    break
                n, prof, last = resid_targets(c, cap, hl)
                if np.isfinite(n).all() and np.abs(n).max() <= SIDE_CAP and np.abs(n).sum() > 0:
                    install(n, {"kind": "resid_block", "c": c, "cap": cap, "hl": hl, "through": str(last.date()), "targets_mw": [round(float(v), 1) for v in n]})
                    print(datetime.now(timezone.utc).isoformat(timespec="seconds"), f"through {last.date()} last{count} {total/1e3:+,.0f}k targets", " ".join(f"{v:+.0f}" for v in n), flush=True)
            except Exception as error:  # keep the previous profile on any fault
                print(datetime.now(timezone.utc).isoformat(timespec="seconds"), "skip:", repr(error)[:200], flush=True)
            time.sleep(every)
