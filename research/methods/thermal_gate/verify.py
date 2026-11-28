"""Compare fresh refits with the original fitted bytes and every saved retrospective forecast."""

import hashlib
import json
import pickle
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from frozen import HERE, MODELS, load_model
from candidate import DAY, HOUR, ROOT, gates, predict, v
from physical import phys_forecast


def verify():
    """Verify source and input hashes and return the maximum model discrepancy over the independent cohort."""
    manifest = json.loads((HERE / "manifest.json").read_text())
    for directory, kind in [
        (HERE, "source_sha256"),
        (MODELS, "private_artifact_sha256"),
    ]:
        for name, digest in manifest[kind].items():
            if hashlib.sha256((directory / name).read_bytes()).hexdigest() != digest:
                raise ValueError(f"Unexpected artifact {name}")
    originals = load_model("model.pkl"), load_model("physical.pkl")
    refits = (
        pickle.loads((ROOT / "model-refit.pkl").read_bytes()),
        pickle.loads((ROOT / "physical-refit.pkl").read_bytes()),
    )
    historical = pd.read_parquet(ROOT / "reconstructed.parquet")
    physical = pd.read_parquet(ROOT / "physical-reconstructed.parquet")
    h, q = gates()
    maxerr = 0.0
    with threadpool_limits(limits=1):
        for day, captured in historical.groupby(historical.index.normalize()):
            idx = captured.index
            ctx = h[(h.index >= day - 45 * DAY) & (h.index < day)].copy()
            ctx.loc[
                ctx.index >= day - 12 * HOUR,
                [v.SETTLE, "demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"],
            ] = np.nan
            for da_model, sp_model in [originals, refits]:
                forecast = predict(h, q, idx, da_model)
                phys_sp = phys_forecast(h.loc[idx], ctx, sp_model)[0]
                delta = (forecast[captured.columns] - captured).abs().to_numpy()
                maxerr = max(
                    maxerr,
                    np.nanmax(delta),
                    np.max(np.abs(phys_sp - physical.sp2.loc[idx])),
                )
    if len(historical) != 696 or maxerr > 1e-9:
        raise ValueError(f"Refit differs across {len(historical)} hours by {maxerr}")
    print(
        f"All manifest hashes match; {len(historical)} original and refitted hourly forecasts match at max delta {maxerr:g}."
    )


if __name__ == "__main__":
    verify()
