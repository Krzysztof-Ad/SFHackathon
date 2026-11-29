"""Recover signed positions and cash on separately cached later release curves."""

import argparse
import sqlite3
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from grade_frozen_physical_book import grade


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("engine", "ledger", "forward", "curves", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.engine))
    import score_wider_phase

    rows = []
    with sqlite3.connect(args.ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for d in pd.date_range("2026-02-17", "2026-03-19"):
            args.start, args.end = str(d.date()), str((d + pd.Timedelta(days=1)).date())
            if not (args.forward / f"{args.start}.json").exists():
                print(f"No dated V5 receipt on {args.start}")
                continue
            x = grade(args, score_wider_phase, db)
            if (x.high - x.low).abs().max() > 0.01:
                raise ValueError(f"Unresolved tie in {args.start}")
            for label, name in (("v3_native", "native"), ("v5_no_trail", "physical")):
                rows.append(pd.DataFrame(dict(time=x.hour, cap=60, model=label,
                                              pnl=x[name], position=x[name+"_net"])))
    pd.concat(rows, ignore_index=True).to_parquet(args.output)
