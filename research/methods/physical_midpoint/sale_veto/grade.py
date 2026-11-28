"""Score sale-only sizing and the frozen adverse controls against original released curves."""
import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SOURCES = HERE.parent / "position_veto"
sys.path.insert(0, str(SOURCES))
spec = importlib.util.spec_from_file_location("sizing_grader", SOURCES / "grade.py")
engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(engine)
engine.HERE = HERE
engine.DEST = engine.DATA / "sale-veto"
DEST = engine.DEST


def one(file, auction):
    """Validate the dedicated sealed quantities and select matching full-curve valuations."""
    rec = json.loads(file.read_bytes())
    ds = rec["day"]
    block = json.loads((DEST / f"{ds}.book.json").read_bytes())
    fx = pd.DataFrame(block["decisions"]).set_index("utc")
    fx.index = pd.to_datetime(fx.index, utc=True)
    graded = engine.one(file, auction)
    if graded is None:
        return None
    native = graded[graded.model.eq("full")].set_index("utc")
    pieces = [graded[graded.model.isin(["full", "veto", "half"])]]
    for name, field, side in [
        ("sale_only", "veto", -1),
        ("buy_only", "veto", 1),
        ("sale_balanced", "balanced", -1),
        ("sale_inverted", "reverse", -1),
    ]:
        model = graded[graded.model.eq(field)].set_index("utc")
        selected = model.active & model.predicted_side.eq(side)
        quantity = {"sale_only": [6, 3], "buy_only": [3, 6], "sale_balanced": [4.5, 4.5], "sale_inverted": [3, 6]}[name]
        if any(fx.loc[t, name] != (quantity if active else [6, 6]) for t, active in selected.items()):
            raise ValueError(f"{ds} {name} does not match sealed volume")
        book = pd.concat([model[selected], native[~selected]]).sort_index()
        pieces.append(book.reset_index().assign(model=name))
    return pd.concat(pieces, ignore_index=True)


def grade(auction):
    """Recompute incremental scores after each official settlement and output paired risks."""
    parts = []
    for f in sorted(DEST.glob("2025-??-??.json")):
        out = DEST / f"grade-{f.stem}.parquet"
        if not out.exists():
            z = one(f, auction)
            if z is None:
                continue
            z.to_parquet(out, index=False)
        parts.append(pd.read_parquet(out))
    if not parts:
        return 0
    allrows = pd.concat(parts)
    daily = allrows.groupby(["day", "model"]).pnl.sum().unstack()
    daily.to_csv(DEST / "daily.csv")
    sums = allrows.groupby("model")[["pnl", "gross", "feedback", "s5", "s15", "lo", "hi"]].sum()
    for col in daily:
        eq = np.r_[0, daily[col].cumsum()]
        sums.loc[col, "drawdown"] = (np.maximum.accumulate(eq) - eq).max()
        sums.loc[col, "worst_day"] = daily[col].min()
        pair = daily.sale_only - daily[col]
        sums.loc[col, ["sale_lift", "wins", "ties", "losses", "ex_best_two"]] = [pair.sum(), (pair > .01).sum(), (pair.abs() <= .01).sum(), (pair < -.01).sum(), pair.sum() - pair.nlargest(2).sum()]
    sums.to_csv(DEST / "summary.csv")
    return len(daily)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("auction_source", type=Path)
    p.add_argument("--watch", action="store_true")
    args = p.parse_args()
    sys.path.insert(0, str(args.auction_source / "research/methods"))
    import score_wider_phase as auction
    previous = 0
    while True:
        days = grade(auction)
        if days != previous:
            print("Settled", days, flush=True)
        if days == 12 or not args.watch:
            break
        previous = days
        time.sleep(5)
