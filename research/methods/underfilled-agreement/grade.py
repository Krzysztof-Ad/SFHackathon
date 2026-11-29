"""Reconcile official cash and independently re-clear the candidate, original V5 and pinned V3."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from agreement import DAY, HERE, sha


def grade(args, db, build):
    """Grade each complete UTC day and record missing gates or missing sources separately."""
    sys.path.insert(0, str(args.engine))
    import score_wider_phase as engine

    rows, gaps, sources = [], [], []
    for day in pd.date_range(args.first, args.last, tz="UTC"):
        try:
            record, native, phys, da, vn, pn = build(args, db, day)
            if args.sealed:
                paper = json.loads(
                    (HERE / "forward" / f"{day.date()}.json").read_bytes()
                )
                if "gap" in paper:
                    raise ValueError(paper["gap"])
                stamp = pd.Timestamp(paper.pop("local_utc"))
                if paper != record or not pd.Timestamp(
                    record["source_utc"]
                ) <= stamp < pd.Timestamp(record["deadline"]):
                    raise ValueError("Capture mismatch")
            row = db.execute(
                "SELECT data FROM results WHERE round_id=? AND complete=1",
                (record["round"],),
            ).fetchone()
            if not row:
                raise ValueError("Unsettled or unavailable")
            result = json.loads(row[0])
            if (
                result.get("voided_by")
                or not result["score"]["pnl_complete"]
                or result["round_id"] != record["round"]
            ):
                raise ValueError("Invalid official result")
            market_path = (
                args.curves / f"curves-{day.date()}-{(day + DAY).date()}.parquet"
            )
            market = pd.read_parquet(market_path).groupby("delivery_utc")
            official = engine.order_frame(result["orders"]).groupby("delivery_utc")
            daily = []
            for i, t in enumerate(pd.date_range(day, periods=24, freq="h")):
                own = official.get_group(t)
                buys, sells = (
                    own.groupby("side")
                    .filled_mw.sum()
                    .reindex(["buy", "sell"], fill_value=0)
                )
                curve = engine.normalize_prices(
                    *market.get_group(t)[engine.CURVES].to_numpy().T
                )
                stripped, _ = engine.validate_reinsertion(
                    curve,
                    engine.arrays(own),
                    own.iloc[0].day_ahead_price_eur_mwh,
                    (buys, sells),
                )
                actual = own.pnl_eur.sum()
                settlement = own.iloc[0].realised_price_eur_mwh
                obs = dict(
                    hour=t,
                    actual=actual,
                    direction=record["direction"][i],
                    forecast_da=da[i],
                    native_proxy_mw=vn[i],
                    v5_proxy_mw=pn[i],
                )
                for name, book, size in [
                    ("v3", native, np.full(10, 6.0)),
                    ("one_rung", record, np.full(10, 6.0)),
                    ("v5", phys, phys["mw"][i]),
                ]:
                    bp, sp = np.asarray(book["buy"][i]), np.asarray(book["sell"][i])
                    price, (b0, b1), (s0, s1) = engine.fill_bounds(
                        stripped, (bp, sp, size, size)
                    )
                    obs[name] = (b0 - s0) * (settlement - price)
                    obs[name + "_net"] = b0 - s0
                    obs[name + "_queue_width"] = abs(
                        ((b1 - s0) - (b0 - s1)) * (settlement - price)
                    )
                if not obs["direction"] and (
                    obs["v3"] != obs["one_rung"] or obs["v3_net"] != obs["one_rung_net"]
                ):
                    raise ValueError("Unchanged product differs from native")
                daily.append(obs)
            rows.extend(daily)
            sources.append(
                dict(
                    day=record["day"],
                    round=record["round"],
                    forecast=record["forecast_sha256"],
                    native=record["native_sha256"],
                    v5=record["v5_sha256"],
                    curve=sha(market_path.read_bytes()),
                    official=sha(row[0].encode()),
                )
            )
        except (FileNotFoundError, ValueError, KeyError) as exc:
            gaps.append(dict(day=str(day.date()), reason=str(exc)))
    if not rows:
        raise ValueError(gaps)
    pd.DataFrame(rows).to_csv(args.output, index=False, float_format="%.9f")
    pd.DataFrame(sources).to_csv(args.output.with_suffix(".sources.csv"), index=False)
    args.output.with_suffix(".gaps.json").write_text(json.dumps(gaps, indent=2) + "\n")
