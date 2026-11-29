"""Write the ladder profile JSON that the live/v3-highs writer reads at every round.

Usage: python make_profile.py OUT.json [--k 0.5] [--clip 10] [--install]
The profile is the verified candidate for the 60 and 180 MW caps: a span-14 ladder (span 18 at 180 MW),
all sell MW on the outer native offsets (>= 18 EUR) for delivery hours 10..15 UTC, and the center
moved by k * clip(S_hat) with the linear spread forecast in s_hat_coef.csv. --install also appends
the profile to ladder-history.jsonl with the current UTC time so shadow.py can recover each center.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
WORK = Path.home() / ".local/state/sfhackathon/research/live-highs"
L = np.linspace(0.0, 1.0, 10) ** 1.35
NATIVE = 4.5 + 30.5 * L


# Change of the non-physical spread residual by UTC hour from the late 60 MW era to the first 34 days at
# 180 MW (EUR/MWh): the crowd became long around midday. Demeaned before use, so the day's level is untouched.
CROWD_SHIFT_180 = np.array([-8, -12, -10, -7, -10, -12, -1, 2, -1, -17, -20, -23, -27, -22, -17, -8,
                            -7, -2, 0, -6, -14, -13, -13, -8], float)
PARK_OFFSET = 150.0  # EUR/MWh from the center; MW parked there practically never fills


def entry(k, clip, buy=(4.5, 14.0), sell=(4.5, 14.0), midday=range(10, 16), mid_min=18.0, day=0.0, shape=0.0, lean=0.0,
          active=1.0, hour_profile=0.0):
    """Return one cap's profile entry; k = 0 omits the tilt; day adds the day-level forecast (day_coef.json).

    active < 1 quotes only that share of the side cap on nine rungs and parks the rest PARK_OFFSET away.
    hour_profile scales CROWD_SHIFT_180 (demeaned) into the tilt's hour-of-day terms.
    """
    if active < 1.0:
        grid = np.linspace(0.0, 1.0, 9) ** 1.35
        offsets = lambda b: (b[0] + b[1] * grid).round(4).tolist() + [PARK_OFFSET]  # noqa: E731
        weights = [active / 9.0] * 9 + [1.0 - active]
    else:
        offsets = lambda b: (b[0] + b[1] * L).round(4).tolist()  # noqa: E731
        weights = [1.0] * 10
    out = {
        "buy_offsets": offsets(buy), "buy_weights": weights,
        "sell_offsets": offsets(sell), "sell_weights": weights,
        "center_shift": 0.0, "shape_b": shape, "shape_clip": 10.0, "net_lean_c": lean,
    }
    if midday:
        outer = NATIVE[NATIVE >= mid_min].round(4).tolist()
        mid_weights = [1.0] * len(outer)
        if active < 1.0:
            mid_weights = [active / len(outer)] * len(outer) + [1.0 - active]
            outer = outer + [PARK_OFFSET]
        out["hour_overrides"] = [{"hours": list(midday), "sell_offsets": outer, "sell_weights": mid_weights}]
    if k > 0:
        coef = pd.read_csv(HERE / "s_hat_coef.csv", index_col=0)
        out["tilt"] = {"k": k, "clip": clip, "intercept": float(coef.intercept.iloc[0]),
                       "features": {name: [float(r.mu), float(r.sd), float(r.beta)] for name, r in coef.iterrows()}}
        if hour_profile:
            adjust = hour_profile * (CROWD_SHIFT_180 - CROWD_SHIFT_180.mean())
            for h in range(24):
                mu, sd, beta = out["tilt"]["features"][f"h{h}"]
                out["tilt"]["features"][f"h{h}"] = [mu, sd, beta + float(adjust[h]) * sd]  # adds adjust[h] EUR at hour h
        if day > 0:
            spec = json.loads((HERE / "day_coef.json").read_text())
            out["tilt"]["day"] = {"intercept": spec["intercept"], "weight": day, "features": spec["features"]}
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out")
    parser.add_argument("--k", type=float, default=0.5)
    parser.add_argument("--clip", type=float, default=10.0)
    parser.add_argument("--span180", type=float, default=18.0)
    parser.add_argument("--k180", type=float, default=None, help="tilt strength at 180 MW (default: --k)")
    parser.add_argument("--clip180", type=float, default=None, help="tilt clip at 180 MW (default: --clip)")
    parser.add_argument("--day", type=float, default=0.0, help="weight of the day-level forecast in the tilt level (0..1)")
    parser.add_argument("--shape", type=float, default=0.0, help="shrink of V3's intraday fair profile in the center (0..0.5)")
    parser.add_argument("--lean", type=float, default=0.0, help="EUR/MWh center lean per unit of yesterday's net position over cap")
    parser.add_argument("--active180", type=float, default=1.0, help="share of the 180 MW side cap actually quoted (rest parked far away)")
    parser.add_argument("--hourprofile180", type=float, default=0.0, help="strength of the 180 MW crowd hour-profile adjustment")
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args()
    # 180 MW uses span 18: within 5% of span 14 at the estimated settlement feedback and 12% better at twice it.
    k180 = args.k if args.k180 is None else args.k180
    clip180 = args.clip if args.clip180 is None else args.clip180
    profile = {"60": entry(args.k, args.clip, day=args.day, shape=args.shape, lean=args.lean),
               "180": entry(k180, clip180, buy=(4.5, args.span180), sell=(4.5, args.span180), day=args.day, shape=args.shape, lean=args.lean,
                            active=args.active180, hour_profile=args.hourprofile180)}
    target = Path(args.out)
    temporary = target.with_suffix(".next")
    temporary.write_text(json.dumps(profile))
    temporary.replace(target)  # atomic, the writer never sees a half-written file
    if args.install:
        with (WORK / "ladder-history.jsonl").open("a") as log:
            log.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "profile": profile}) + "\n")
    print("wrote", target)
