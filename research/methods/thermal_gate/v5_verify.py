"""Refit a historical V5 artifact from its exact saved input panels without consulting the live ledger or API."""

import argparse
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
import v5


def verify(day):
    """Compare original and isolated refit gate predictions and report byte-level reproduction of model and panels."""
    original, proof = v5.load(day)
    fit_day = v5.block(day)
    source = v5.OUT / "fits" / str(fit_day.date())
    training = source / "training-gates.parquet"
    quotes = source / "prompt.parquet"
    if (
        v5.digest(training) != proof["training_sha256"]
        or v5.digest(quotes) != proof["prompt_sha256"]
    ):
        raise ValueError("Saved training inputs do not match the original fit")
    days = [
        d
        for d in pd.date_range(fit_day, periods=14, freq="D")
        if (v5.DATA / "gate-inputs" / f"hourly-{d.date()}.parquet").exists()
    ]
    reference = pd.concat([v5.forecast(d, original) for d in days])
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.object(v5, "OUT", Path(tmp)),
        patch.object(
            v5,
            "gates",
            return_value=(pd.read_parquet(training), pd.read_parquet(quotes)),
        ),
    ):
        v5.fit(fit_day)
        refitted, new = v5.load(day)
        repeated = pd.concat([v5.forecast(d, refitted) for d in days])
    error = (repeated - reference).abs().max()
    if not np.allclose(repeated, reference, atol=1e-9, rtol=0, equal_nan=True):
        raise ValueError("V5 model refit changed gate predictions")
    print(
        json.dumps(
            dict(
                first=str(days[0].date()),
                last=str(days[-1].date()),
                hours=len(repeated),
                original_sha256=proof["model_sha256"],
                refit_sha256=new["model_sha256"],
                byte_identical=proof["model_sha256"] == new["model_sha256"],
                max_numeric_error={k: float(v) for k, v in error.items()},
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("day")
    with threadpool_limits(limits=1):
        verify(pd.Timestamp(parser.parse_args().day, tz="UTC"))
