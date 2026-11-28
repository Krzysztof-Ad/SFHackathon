"""Grade predeadline wide paper books against released auction curves and official team outcomes."""

import argparse
import hashlib
import json
import sqlite3
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from replay_v3_allocation import LEDGER
from replay_v3_allocation_curves import CURVES, normalize_prices

PRICE_TOL = 0.00011
MW_TOL = 0.00201
POLICIES = ("V3_native", "directional", "neutral", "tight14", "midpoint_native")


def overlay(curve, book):
    """Add all positive team rungs to cumulative supply and demand on an exact shared price grid."""
    prices, supply, demand = curve
    bid, ask, buy, sell = book
    bid, buy = bid[buy > 0], buy[buy > 0]
    ask, sell = ask[sell > 0], sell[sell > 0]
    grid = np.union1d(prices, np.r_[bid, ask])
    supply = np.r_[0.0, supply][np.searchsorted(prices, grid, side="right")]
    demand = np.r_[demand, 0.0][np.searchsorted(prices, grid, side="left")]
    return grid, supply + (grid[:, None] >= ask) @ sell, demand + (grid[:, None] <= bid) @ buy


def remove_book(curve, book):
    """Remove every team MW step, combining our orders at the same rounded price."""
    grid, supply, demand = curve
    levels = [np.diff(supply, prepend=0.0), -np.diff(demand, append=0.0)]
    bid, ask, buy, sell = book
    for steps, prices, volumes in zip(levels, (ask, bid), (sell, buy), strict=True):
        indices = np.searchsorted(grid, prices)
        if (indices >= len(grid)).any() or not np.array_equal(grid[indices], prices):
            raise ValueError("An accepted limit is absent from the released curve")
        np.add.at(steps, indices, -volumes)
        if steps.min() < -MW_TOL:
            raise ValueError("Removing accepted MW produced a negative rival step")
        steps[steps < 0] = 0.0
    supply, demand = levels
    keep = (supply > 0.0005) | (demand > 0.0005)
    return grid[keep], supply.cumsum()[keep], demand[::-1].cumsum()[::-1][keep]


def cross(curve):
    """Return the clearing tick and total cleared MW from an overlaid cumulative curve."""
    prices, supply, demand = curve
    ix = int(np.argmax(supply + 1e-8 >= np.r_[demand[1:], 0.0]))
    return prices[ix], min(supply[ix], demand[ix])


def fill_bounds(curve, book):
    """Return clearing and team buy/sell fill bounds at rounded equal-price rival ties."""
    combined = overlay(curve, book)
    price, cleared = cross(combined)
    grid, supply, demand = combined
    ix = np.searchsorted(grid, price)
    bid, ask, buy, sell = book
    better_market = (demand[ix + 1] if ix + 1 < len(grid) else 0.0, supply[ix - 1] if ix else 0.0)
    at_price = (demand[ix], supply[ix])
    bounds = []
    for limits, volume, market_ahead, market_here, sign in zip(
        (bid, ask), (buy, sell), better_market, at_price, (1, -1), strict=True
    ):
        ahead = volume[sign * (limits - price) > 0].sum()
        tied = volume[limits == price].sum()
        market_tied = market_here - market_ahead
        remaining = np.clip(cleared - market_ahead, 0.0, market_tied)
        lower = ahead + np.clip(remaining - (market_tied - tied), 0.0, tied)
        upper = ahead + np.minimum(remaining, tied)
        bounds.append((float(lower), float(upper)))
    return float(price), bounds[0], bounds[1]


def validate_reinsertion(curve, book, observed_price, official_fills):
    """Strip accepted orders and verify clearing plus exact or queue-feasible official fills."""
    if abs(cross(curve)[0] - observed_price) > PRICE_TOL:
        raise ValueError("Published curve misses the official clearing price")
    residual = remove_book(curve, book)
    reconstructed = overlay(residual, book)
    grid, supply, demand = reconstructed
    published = curve[0]
    on_grid = (
        np.r_[0.0, supply][np.searchsorted(grid, published, side="right")],
        np.r_[demand, 0.0][np.searchsorted(grid, published, side="left")],
    )
    if not np.allclose(on_grid, curve[1:], rtol=0, atol=MW_TOL):
        raise ValueError("Reinserting the accepted book does not recover the released curves")
    price, *bounds = fill_bounds(residual, book)
    if abs(price - observed_price) > PRICE_TOL:
        raise ValueError("Accepted-book reinsertion misses the official clearing price")
    if any(
        fill < lo - MW_TOL or fill > hi + MW_TOL
        for fill, (lo, hi) in zip(official_fills, bounds, strict=True)
    ):
        raise ValueError("Official team fills fall outside the accepted-book queue bounds")
    difference = max(abs(fill - lo) for fill, (lo, _) in zip(official_fills, bounds, strict=True))
    return residual, difference


def order_frame(orders):
    """Normalize the SDK's order keys while retaining duplicate submitted rungs."""
    data = pd.DataFrame(orders)
    data["delivery_utc"] = pd.to_datetime(data.delivery_utc, utc=True)
    data["price_eur_mwh"] = data.price_eur_mwh.round(4)
    return data


def keys(orders):
    """Return the submitted row multiset for comparison with the final receipt."""
    return Counter(
        orders[["delivery_utc", "side", "price_eur_mwh", "volume_mw"]].itertuples(index=False, name=None)
    )


def ledger_round(ledger, game_id, day):
    """Read the latest accepted and non-voided result for the intended game and date."""
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        return db.execute(
            """SELECT rounds.round_id, payload, evidence, data FROM rounds LEFT JOIN results USING(round_id)
            WHERE state='accepted' AND json_extract(evidence, '$.game_id')=?
              AND substr(json_extract(payload, '$.orders[0].delivery_utc'), 1, 10)=?
              AND json_extract(data, '$.voided_by') IS NULL
            ORDER BY json_extract(evidence, '$.accepted_at') DESC LIMIT 1""",
            (game_id, day),
        ).fetchone()


def arrays(orders):
    """Return side price and volume arrays for all accepted rungs on one product."""
    buy = orders[orders.side.eq("buy")]
    sell = orders[orders.side.eq("sell")]
    return (
        buy.price_eur_mwh.to_numpy(),
        sell.price_eur_mwh.to_numpy(),
        buy.volume_mw.to_numpy(),
        sell.volume_mw.to_numpy(),
    )


def rotating_daylight_hours(hours):
    """Return the three selected UTC products for the existing date-ordinal rotation."""
    turn = hours[0].date().toordinal() % 4
    return hours[(hours.hour >= 6) & (hours.hour <= 17) & (hours.hour % 4 == turn)]


def validate_trial_scope(shadow, actual, hours, policy):
    """Verify only audited trial quotes changed, with unchanged MW on every accepted rung."""
    volume_keys = ["delivery_utc", "side", "volume_mw"]
    if Counter(shadow[volume_keys].itertuples(index=False, name=None)) != Counter(
        actual[volume_keys].itertuples(index=False, name=None)
    ):
        raise ValueError("Audited mixed book changed native volumes or rung counts")
    if policy in ("60mw_daylight_tight14", "60mw_full_tight14"):
        daylight = hours[(hours.hour >= 6) & (hours.hour <= 17)]
        expected = hours if policy == "60mw_full_tight14" else daylight
        margins = 4.5 + 14 * np.linspace(0.0, 1.0, 10) ** 1.35
        for hour in expected:
            ref = shadow[shadow.delivery_utc.eq(hour)]
            best_buy = ref.loc[ref.side.eq("buy"), "price_eur_mwh"].max()
            best_sell = ref.loc[ref.side.eq("sell"), "price_eur_mwh"].min()
            center = (best_buy + best_sell) / 2
            candidate = actual[actual.delivery_utc.eq(hour)]
            target = np.r_[(center - margins).round(4), (center + margins).round(4)]
            ordered = np.r_[
                np.sort(candidate[candidate.side.eq("buy")].price_eur_mwh)[::-1],
                np.sort(candidate[candidate.side.eq("sell")].price_eur_mwh),
            ]
            if not np.array_equal(ordered, target):
                raise ValueError("The audited tight-14 book does not match the sealed V3 ladder center")
    elif policy == "60mw_daylight_midpoint_three":
        expected = rotating_daylight_hours(hours)
    elif policy == "60mw_v5_no_trail_native_cap5":
        by_price = ["delivery_utc", "side", "price_eur_mwh"]
        signed = actual.sort_values(by_price).price_eur_mwh.to_numpy()
        native = shadow.sort_values(by_price).price_eur_mwh.to_numpy()
        moves = (signed - native).reshape(24, 20)
        if (np.abs(moves) > 5 + PRICE_TOL).any() or (np.ptp(moves, axis=1) > 2 * PRICE_TOL).any():
            raise ValueError("V5 cap5 changed native spacing or exceeded its quote shift limit")
        return
    else:
        raise ValueError(f"No registered scope for mixed trial policy {policy!r}")
    if keys(shadow[~shadow.delivery_utc.isin(expected)]) != keys(actual[~actual.delivery_utc.isin(expected)]):
        raise ValueError("Audited mixed book changed quotes outside its registered hours")


def grade_day(paper, payload, receipt, result, curve_frame, required=POLICIES[:-1]):
    """Match a final receipt and score all registered paper books on every released product."""
    if not result or result.get("voided_by") or not result["score"]["pnl_complete"]:
        return None
    if (
        result["round_id"] != paper["round_id"]
        or result["game_id"] != paper["game_id"]
        or result["revision"] != receipt["revision"]
    ):
        raise ValueError(
            "Official result, accepted revision, and frozen paper have different identities"
        )
    if max(pd.Timestamp(paper[key]) for key in ("server_verified_at", "capture_time")) >= pd.Timestamp(
        paper["logged_deadline"]
    ):
        raise ValueError("Paper book was frozen after the server deadline")
    actual = order_frame(payload["orders"])
    fills = order_frame(result["orders"])
    if len(actual) != 480 or keys(actual) != keys(fills):
        raise ValueError("Official orders differ from the accepted 480 rungs")
    if not fills.pnl_available.all():
        return None
    hours = pd.DatetimeIndex(pd.to_datetime(paper["delivery"], utc=True))
    if (
        len(hours) != 24
        or not hours.is_unique
        or set(actual.delivery_utc) != set(hours)
        or set(curve_frame.delivery_utc) != set(hours)
    ):
        raise ValueError("Frozen, accepted and released products differ")
    books = {
        name: np.asarray(data)
        for cap, candidate in paper["books"].items()
        if float(cap) == 60
        for name, data in candidate.items()
        if name in POLICIES
    }
    if not set(required).issubset(books):
        raise ValueError("Missing a preregistered core comparison")
    caps = paper["order_constraints"]
    for name, ladder in books.items():
        if (
            ladder.shape not in ((3, 24, 10), (4, 24, 10))
            or not np.isfinite(ladder).all()
            or (ladder[0] < caps["price_floor_eur_mwh"]).any()
            or (ladder[1] > caps["price_cap_eur_mwh"]).any()
            or (ladder[0] >= ladder[1]).any()
            or (ladder[2:] < 0).any()
            or (ladder[2:].sum(axis=-1) > 60 + MW_TOL).any()
        ):
            raise ValueError(f"Invalid frozen {name} ladder")
    shadow = order_frame(paper["full_v3"])
    bid, ask, native_size = books["V3_native"]
    planned_native = Counter(
        (hour, side, price, volume)
        for i, hour in enumerate(hours)
        for side, prices in (("buy", bid), ("sell", ask))
        for price, volume in zip(prices[i].round(4), native_size[i], strict=True)
    )
    if keys(shadow) != planned_native:
        raise ValueError("Frozen native ladder does not match its full V3 order shadow")
    native_actual = keys(shadow) == keys(actual)
    if not native_actual:
        proof = paper["incumbent_acceptance"]
        if (
            not proof.get("trial_shadow_sha256")
            or pd.Timestamp(proof["trial_shadow_captured"]) >= pd.Timestamp(receipt["accepted_at"])
        ):
            raise ValueError("Frozen native shadow has no matching pre-submit trial audit")
        validate_trial_scope(shadow, actual, hours, proof["trial_shadow_policy"])
    rows = []
    for i, hour in enumerate(hours):
        own = fills[fills.delivery_utc.eq(hour)]
        if own.day_ahead_price_eur_mwh.nunique() != 1 or own.realised_price_eur_mwh.nunique() != 1:
            raise ValueError(f"Missing or inconsistent official marks at {hour}")
        marks = own.iloc[0]
        observed, settlement = marks.day_ahead_price_eur_mwh, marks.realised_price_eur_mwh
        spread = settlement - observed
        if not np.isfinite([settlement, observed]).all() or own.filled_mw.isna().any():
            raise ValueError(f"Missing official market or fill data at {hour}")
        sign = own.side.map({"buy": 1, "sell": -1})
        priority = sign * (own.price_eur_mwh - observed)
        too_good = priority > PRICE_TOL
        too_bad = priority < -PRICE_TOL
        if (
            ((own.filled_mw < -MW_TOL) | (own.filled_mw > own.volume_mw + MW_TOL)).any()
            or ((own.loc[too_good].filled_mw - own.loc[too_good].volume_mw).abs() > MW_TOL).any()
            or (own.loc[too_bad].filled_mw.abs() > MW_TOL).any()
        ):
            raise ValueError(f"Official fills violate accepted limit priority at {hour}")
        quantities = own.groupby("side").filled_mw.sum()
        official_fills = (quantities["buy"], quantities["sell"])
        cash = own.pnl_eur.sum()
        implied = (official_fills[0] - official_fills[1]) * (settlement - observed)
        if abs(cash - implied) > 0.01:
            raise ValueError(f"Reported P&L does not reconcile with actual fills at {hour}")
        curve = normalize_prices(
            *curve_frame.loc[curve_frame.delivery_utc.eq(hour), CURVES].to_numpy().T
        )
        accepted = arrays(actual[actual.delivery_utc.eq(hour)])
        residual, fill_error = validate_reinsertion(curve, accepted, observed, official_fills)
        rows.append((hour, "official", cash, cash, cash, sum(official_fills), observed, fill_error))
        for name, ladder in books.items():
            bid, ask, buy, *sell = ladder[:, i]
            sell = sell[0] if sell else buy
            cleared, (b0, b1), (s0, s1) = fill_bounds(residual, (bid, ask, buy, sell))
            margins = ((b0 - s1) * (settlement - cleared), (b1 - s0) * (settlement - cleared))
            point = (b0 - s0) * (settlement - cleared)
            if name == "V3_native" and native_actual:
                price_ok = abs(cleared - observed) <= PRICE_TOL
                cash_tolerance = max(0.02, 2 * MW_TOL * abs(spread) + PRICE_TOL * sum(official_fills))
                cash_ok = min(margins) - cash_tolerance <= implied <= max(margins) + cash_tolerance
                if not (price_ok and cash_ok):
                    raise ValueError(f"Frozen native paper does not recover official cash at {hour}")
                point = cash
                margins = (cash, cash)
                b0, s0 = official_fills
            rows.append((hour, name, point, min(margins), max(margins), b0 + s0, cleared, fill_error))
    output = pd.DataFrame(
        rows,
        columns=[
            "time",
            "policy",
            "cash",
            "cash_low",
            "cash_high",
            "mwh",
            "clearing",
            "official_fill_error_mw",
        ],
    )
    if abs(output[output.policy.eq("official")].cash.sum() - result["score"]["pnl_eur"]) > 0.01:
        raise ValueError("Hourly reported cash does not match the official day score")
    return output


def trial_paper(paper, audit_bytes, payload, receipt):
    """Use the original pre-submit V3 audit to score a trial separately from ordinary papers."""
    from paper_v3_physical_ladders import native_ladder

    audit = json.loads(audit_bytes)
    saved = pd.Timestamp(audit["captured"])
    if (
        not audit.get("used")
        or audit["round_id"] != paper["round_id"]
        or audit.get("incumbent_release") != "f0b3bba366e74a8fed5c0f0d91f2ba6b3863e7ff"
        or saved >= min(pd.Timestamp(receipt["accepted_at"]), pd.Timestamp(paper["logged_deadline"]))
        or keys(order_frame(audit["orders"])) != keys(order_frame(payload["orders"]))
    ):
        raise ValueError("The pre-submit trial audit differs from the accepted round")
    hours = pd.DatetimeIndex(pd.to_datetime(paper["delivery"], utc=True))
    _, ladder = native_ladder(audit["full_v3"], hours, paper["order_constraints"])
    return {
        **paper,
        "full_v3": audit["full_v3"],
        "incumbent_acceptance": {
            **paper["incumbent_acceptance"],
            "trial_shadow_sha256": hashlib.sha256(audit_bytes).hexdigest(),
            "trial_shadow_captured": audit["captured"],
            "trial_shadow_policy": audit["policy"],
        },
        "books": {"60": {"V3_native": ladder}},
    }


def observe(ledger, papers, curves, output, seconds, schedule, trial_audit=None):
    """Follow the registered wider-cap dates without making API requests."""
    output.mkdir(parents=True, exist_ok=True)
    last_states = {}
    stop = time.monotonic() + seconds
    while time.monotonic() < stop:
        if not schedule.exists():
            time.sleep(3)
            continue
        race = json.loads(schedule.read_text())
        dates = race["delivery_days"]
        pending = False
        for day in dates:
            path = output / f"graded-{day}.parquet"
            if path.exists():
                continue
            pending = True
            ledger_record = ledger_round(ledger, race["game_id"], day)
            paper_path = papers / f"ladders-{day}.json"
            curve_path = next(iter(sorted(curves.glob(f"curves-{day}-*.parquet"))), None)
            state = "waiting accepted book"
            if ledger_record:
                rid, raw, recorded, result = ledger_record
                payload, receipt = json.loads(raw), json.loads(recorded)
                state = f"accepted {receipt['accepted_at']}, {len(payload['orders'])} rows"
                if paper_path.exists():
                    state += ", predeadline papers saved"
                if result and curve_path and paper_path.exists():
                    try:
                        paper = json.loads(paper_path.read_text())
                        if (
                            paper["round_id"] != rid
                            or paper["incumbent_acceptance"]["book_sha256"]
                            != hashlib.sha256(raw.encode()).hexdigest()
                        ):
                            raise ValueError("Frozen/configured accepted book identity changed")
                        required = POLICIES[:-1]
                        if trial_audit:
                            paper = trial_paper(paper, trial_audit.read_bytes(), payload, receipt)
                            required = ("V3_native",)
                        hourly = grade_day(
                            paper, payload, receipt, json.loads(result), pd.read_parquet(curve_path),
                            required=required,
                        )
                    except (OSError, ValueError, KeyError) as error:
                        state += f", cannot validate yet ({error})"
                    else:
                        if hourly is not None:
                            scratch = path.with_suffix(".tmp")
                            hourly.to_parquet(scratch, index=False)
                            scratch.replace(path)
                            cash = hourly.groupby("policy").cash.sum().round(2).to_dict()
                            state = f"graded at {datetime.now(UTC).isoformat()} {cash}"
            if last_states.get(day) != state:
                print(day, state, flush=True)
                last_states[day] = state
        if not pending:
            break
        time.sleep(3)
    completed = sorted(output.glob("graded-*.parquet"))
    if completed:
        history = pd.concat(pd.read_parquet(file) for file in completed)
        print(f"{len(completed)} complete graded days")
        print(summarize(history).round(2).to_string())


def summarize(history):
    """Report chronological downside and matched edge, keeping optional policies paired."""
    daily = history.groupby([history.time.dt.normalize(), "policy"])[
        ["cash", "cash_low", "cash_high", "mwh"]
    ].sum()
    native = daily.xs("V3_native", level="policy").cash
    rows = []
    for policy in POLICIES:
        if policy not in daily.index.get_level_values("policy"):
            continue
        matched = daily.xs(policy, level="policy")
        cash = matched.cash
        edge = cash - native.reindex(cash.index)
        equity = np.r_[0.0, cash.cumsum()]
        rows.append(
            {
                "policy": policy,
                "days": len(cash),
                "gross": cash.sum(),
                "mwh": matched.mwh.sum(),
                "worst_day": cash.idxmin().date(),
                "worst_eur": cash.min(),
                "loss_days": int(cash.lt(0).sum()),
                "max_drawdown": (np.maximum.accumulate(equity) - equity).max(),
                "paired_edge": edge.sum(),
                "edge_lo": (matched.cash_low - native.reindex(cash.index)).sum(),
                "edge_hi": (matched.cash_high - native.reindex(cash.index)).sum(),
                "edge_drop_best_two": edge.sum() - edge.nlargest(2).sum(),
            }
        )
    return pd.DataFrame(rows).set_index("policy")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=LEDGER)
    parser.add_argument("--papers", type=Path, required=True)
    parser.add_argument("--curves", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=1200)
    parser.add_argument("--schedule", type=Path, help="Registered cohort manifest")
    parser.add_argument("--trial-audit", type=Path, help="Exact pre-submit audit for a one-day trial")
    args = parser.parse_args()
    schedule = args.schedule or args.papers / "first-60-schedule.json"
    observe(args.ledger, args.papers, args.curves, args.output, args.seconds, schedule, args.trial_audit)


if __name__ == "__main__":
    main()
