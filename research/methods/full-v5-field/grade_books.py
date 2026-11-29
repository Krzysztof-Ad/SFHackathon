"""Re-clear original untrailed V5 and pinned V3 on each available complete local auction."""

import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from grade_frozen_physical_book import grade


def compile_days(args):
    """Return hourly model cash, changed net MWh and a reason for every excluded day."""
    sys.path.insert(0, str(args.engine))
    import score_wider_phase

    frames, gaps, sources = [], [], []
    with sqlite3.connect(args.ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for day in pd.date_range(args.first, args.last):
            args.start, args.end = (
                str(day.date()),
                str((day + pd.Timedelta(days=1)).date()),
            )
            try:
                frame = grade(args, score_wider_phase, db).set_index("hour")
                if not (frame.high - frame.low).abs().lt(0.01).all():
                    raise ValueError("Nonzero V5 queue uncertainty")
                frame["changed"] = (frame.native_net - frame.physical_net).abs()
                frames.append(
                    frame[["native", "physical", "changed", "actual"]].rename(
                        columns={"native": "v3", "physical": "v5"}
                    )
                )
                receipt = json.loads((args.forward / f"{args.start}.json").read_bytes())
                (official,) = db.execute(
                    "SELECT data FROM results WHERE round_id=? AND complete=1",
                    (receipt["round_id"],),
                ).fetchone()
                curve = args.curves / f"curves-{args.start}-{args.end}.parquet"
                sources.append(
                    dict(
                        delivery=args.start,
                        round=receipt["round_id"],
                        forecast_sha256=receipt["forecast_sha256"],
                        v5_book_sha256=receipt["no_trail_sha256"],
                        curve_sha256=hashlib.sha256(curve.read_bytes()).hexdigest(),
                        result_sha256=hashlib.sha256(official.encode()).hexdigest(),
                    )
                )
            except (ValueError, FileNotFoundError) as exc:
                gaps.append(dict(day=args.start, reason=str(exc)))
    if not frames:
        raise ValueError(f"No complete auction in this interval: {gaps}")
    pd.concat(frames).to_csv(args.output, float_format="%.9f")
    pd.DataFrame(sources).to_csv(args.output.with_suffix(".sources.csv"), index=False)
    args.output.with_suffix(".gaps.json").write_text(json.dumps(gaps, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first")
    parser.add_argument("last")
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--engine",
        type=Path,
        default=Path("/private/tmp/sfh-public-rally/research/methods"),
    )
    parser.add_argument(
        "--curves", type=Path, default=Path("/private/tmp/sfh-thermal-gate")
    )
    parser.add_argument(
        "--forward", type=Path, default=Path("/private/tmp/sfh-thermal-gate/v5/forward")
    )
    parser.add_argument(
        "--ledger",
        type=Path,
        default=Path.home() / ".local/state/sfhackathon/live/ledger.sqlite3",
    )
    compile_days(parser.parse_args())
