"""Resolve pre-submission native V3 books on multirow trial dates."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

TRIALS = Path.home() / ".local/state/sfhackathon/live/trials"


def trial_shadow(round_id, accepted_at, deadline):
    """Return the recorded native V3 shadow only for the same round and a capture before acceptance and deadline."""
    paths = list(TRIALS.glob(f"*/{round_id}.json"))
    if len(paths) > 1:
        raise ValueError("Multiple trial shadows for one round")
    if not paths:
        return None
    audit = json.loads(paths[0].read_text())
    if not audit["used"]:
        return None
    if audit["round_id"] != round_id or pd.Timestamp(audit["captured"]) >= min(
        pd.Timestamp(accepted_at), pd.Timestamp(deadline)
    ):
        raise ValueError("Unverified trial shadow")
    return audit["full_v3"]


def native_arrays(rows, grid):
    """Return each hour's native buy and sell limits near-to-far and its matched rung sizes in MW."""
    q = pd.DataFrame(rows)
    q["t"] = pd.to_datetime(q.delivery_utc, utc=True)
    out = []
    for side in ["buy", "sell"]:
        s = q[q.side == side].sort_values(
            ["t", "price_eur_mwh"], ascending=[True, side == "sell"]
        )
        if not s.groupby("t").size().eq(10).all() or not pd.DatetimeIndex(
            s.t.unique()
        ).equals(grid):
            raise ValueError("Incomplete 10-rung shadow grid")
        out.append(
            tuple(
                s[c].to_numpy().reshape(24, 10) for c in ["price_eur_mwh", "volume_mw"]
            )
        )
    (buy, bsize), (sell, ssize) = out
    if not np.array_equal(bsize, ssize):
        raise ValueError("Different native side sizes")
    return buy, sell, bsize
