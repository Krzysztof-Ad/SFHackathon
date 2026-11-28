"""Score frozen one-sided V3 ladders, with independent re-clearing and equal-price fill bounds."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from paper_tight_side import decision, digest


def score(
    day,
    papers,
    centers,
    decisions,
    curves,
    ledger,
    auction,
    retrospective=False,
    v5=None,
):
    """Re-clear four books for a complete gate. Prospective runs require an intact decision receipt."""
    book_path = papers / f"ladders-{day}.json"
    forecast_path = centers / f"centers-{day}.parquet"
    paper = json.loads(book_path.read_text())
    forecast = pd.read_parquet(forecast_path, columns=["da"])
    source_hash = digest(forecast_path)
    if source_hash != paper["physical_price_sha256"]:
        raise ValueError("Forecast is different from the one registered with the book")
    choices = decision(paper, forecast)
    if v5:
        if not retrospective:
            raise ValueError(
                "The spread agreement study uses a separately registered rule"
            )
        v5_receipt = json.loads((v5 / f"{day}.json").read_text())
        v5_path = v5 / f"forecast-{day}.parquet"
        if (
            v5_receipt["round_id"] != paper["round_id"]
            or digest(v5_path) != v5_receipt["forecast_sha256"]
            or pd.Timestamp(v5_receipt["server_after_book"])
            >= pd.Timestamp(paper["logged_deadline"])
            or pd.Timestamp(v5_receipt["deadline"])
            != pd.Timestamp(paper["logged_deadline"])
        ):
            raise ValueError("Unmatched or late V5 forecast")
        older = pd.read_parquet(forecast_path).sp2
        newer = pd.read_parquet(v5_path).physical_spread
        if not older.index.equals(newer.index) or not np.isfinite([older, newer]).all():
            raise ValueError("Incomplete or mismatched hourly forecasts")
        choices = np.select(
            [(older > 0) & (newer > 0), (older < 0) & (newer < 0)],
            ["buy", "sell"],
            default="native",
        ).tolist()
    if not retrospective:
        receipt = json.loads((decisions / f"{day}.json").read_text())
        deadline = pd.Timestamp(paper["logged_deadline"])
        if (
            receipt["source_book"] != digest(book_path)
            or receipt["source_forecast"] != source_hash
            or receipt["round_id"] != paper["round_id"]
            or choices != receipt["directions"]
            or max(pd.Timestamp(receipt["recorded"]), pd.Timestamp(receipt["server"]))
            >= deadline
            or pd.Timestamp(receipt["deadline"]) != deadline
        ):
            raise ValueError("Invalid prospective decision")
    rid, payload, accepted, raw = auction.ledger_round(
        ledger, paper["game_id"], str(day)
    )
    result = json.loads(raw)
    market = pd.read_parquet(
        curves / f"curves-{day}-{day + pd.Timedelta(days=1)}.parquet"
    )
    ref = auction.grade_day(
        paper, json.loads(payload), json.loads(accepted), result, market
    )
    if rid != paper["round_id"] or ref is None:
        raise ValueError("Awaiting matching completed auction")
    trusted = ref.pivot(index="time", columns="policy", values="cash")
    bundles = next(v for k, v in paper["books"].items() if float(k) == 60)
    native = np.asarray(bundles["V3_native"])
    tight = np.asarray(bundles["tight14"])
    if not np.array_equal(native[2], tight[2]):
        raise ValueError("Sizing differs between comparison ladders")
    actual = auction.order_frame(result["orders"])
    rows = []
    for i, (hour, f) in enumerate(forecast.iterrows()):
        own = actual[actual.delivery_utc == hour]
        mark = own.realised_price_eur_mwh.iloc[0]
        clearing = own.day_ahead_price_eur_mwh.iloc[0]
        fills = own.groupby("side").filled_mw.sum()
        original_net = fills.buy - fills.sell
        grid = auction.normalize_prices(
            *market.loc[market.delivery_utc == hour, auction.CURVES].to_numpy().T
        )
        residual, _ = auction.validate_reinsertion(
            grid, auction.arrays(own), clearing, (fills.buy, fills.sell)
        )
        side = choices[i]
        policies = [
            ("native", False, False),
            ("tight", True, True),
            ("gate_side", side == "buy", side == "sell"),
            ("opposite", side == "sell", side == "buy"),
            ("both_if_selected", side != "native", side != "native"),
        ]
        if v5:
            policies.append(("veto", side != "sell", side != "buy"))
        observed = auction.arrays(own)
        frozen_native = (native[0, i], native[1, i], native[2, i], native[2, i])
        actual_is_native = all(
            np.array_equal(np.sort(left), np.sort(right))
            for left, right in zip(observed, frozen_native, strict=True)
        )
        for name, bt, st in policies:
            bid = (tight if bt else native)[0, i]
            ask = (tight if st else native)[1, i]
            qty = native[2, i]
            p, (b0, b1), (s0, s1) = auction.fill_bounds(residual, (bid, ask, qty, qty))
            net = b0 - s0
            volume = b0 + s0
            pnl = net * (mark - p)
            edge = ((b0 - s1) * (mark - p), (b1 - s0) * (mark - p))
            if not bt and not st and actual_is_native:
                net, volume, pnl = (
                    original_net,
                    fills.buy + fills.sell,
                    trusted.at[hour, "V3_native"],
                )
                edge = (pnl, pnl)
            elif bt and st and abs(pnl - trusted.at[hour, "tight14"]) > 0.01:
                raise ValueError("Both-tight book differs from previously graded paper")
            rows.append(
                (
                    hour,
                    name,
                    choices[i],
                    pnl,
                    min(edge),
                    max(edge),
                    volume,
                    pnl - 0.0187 * net * (net - original_net),
                )
            )
    return pd.DataFrame(
        rows,
        columns=[
            "hour",
            "policy",
            "direction",
            "pnl",
            "tie_low",
            "tie_high",
            "mwh",
            "feedback",
        ],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("source", "papers", "centers", "decisions", "curves"):
        p.add_argument(arg, type=Path)
    p.add_argument("start", type=pd.Timestamp)
    p.add_argument("stop", type=pd.Timestamp)
    p.add_argument("--retrospective", action="store_true")
    p.add_argument(
        "--v5",
        type=Path,
        help="Use the sign of both registered physical forecasts as the hourly selector",
    )
    p.add_argument(
        "--ledger",
        type=Path,
        default=Path.home() / ".local/state/sfhackathon/live/ledger.sqlite3",
    )
    a = p.parse_args()
    sys.path.insert(0, str(a.source / "research/methods"))
    import score_wider_phase as auction

    result = pd.concat(
        score(
            d.date(),
            a.papers,
            a.centers,
            a.decisions,
            a.curves,
            a.ledger,
            auction,
            a.retrospective,
            a.v5,
        )
        for d in pd.date_range(a.start, a.stop, inclusive="left")
    )
    daily = result.groupby([result.hour.dt.date, "policy"]).pnl.sum().unstack()
    table = result.groupby("policy")[
        ["pnl", "mwh", "feedback", "tie_low", "tie_high"]
    ].sum()
    table["worst_day"] = daily.min()
    lift = daily.sub(daily.native, axis=0)
    table["gain_ex_best_two"] = lift.sum() - lift.apply(lambda x: x.nlargest(2).sum())
    print(table.round(2).to_string())
