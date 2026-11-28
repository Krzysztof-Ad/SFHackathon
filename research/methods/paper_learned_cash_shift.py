"""Fit and watch a small gate-only model of exact cash differences for fixed V3 quotes."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from paper_v3_physical_ladders import native_reference
from replay_price_preserving_execution import blocked_interval, capped_prices
from score_wider_phase import (
    CURVES, LEDGER, arrays, fill_bounds, grade_day, ledger_round, normalize_prices, order_frame,
    remove_book,
)

START = pd.Timestamp("2025-07-31")
FIRST = pd.Timestamp("2025-10-25")
LAST = pd.Timestamp("2025-11-05")
FEATURES = ["native_minus_da", "physical", "direct", "carry", "utilization", "hour_sin", "hour_cos"]
MOVES = {"down": -5, "native": 0, "up": 5}


def digest(path):
    """Return the SHA-256 of a frozen local source."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze_inputs(day, args):
    """Read the same round's authenticated local gate snapshots and native accepted reference."""
    paper_path = args.papers / f"ladders-{day}.json"
    paper = json.loads(paper_path.read_text())
    rid, raw, receipt, result = ledger_round(args.ledger, paper["game_id"], day)
    payload, receipt = json.loads(raw), json.loads(receipt)
    deadline = pd.Timestamp(paper["logged_deadline"])
    if (
        rid != paper["round_id"] or
        hashlib.sha256(raw.encode()).hexdigest() != paper["incumbent_acceptance"]["book_sha256"] or
        max(pd.Timestamp(paper[k]) for k in ("capture_time", "server_verified_at")) >= deadline
    ):
        raise ValueError("Native reference lacks accepted-book and predeadline proof")
    hours = pd.DatetimeIndex(pd.to_datetime(paper["delivery"], utc=True))
    caps = paper["order_constraints"]
    accepted_proof = {**paper["incumbent_acceptance"], **receipt}
    original, center, native = native_reference(
        args.ledger, payload["orders"], accepted_proof, hours, caps, deadline
    )
    # A supported one-book trial can preserve the width or change it. Its explicit sealed audit wins.
    paper = {**paper, "full_v3": original, "incumbent_acceptance": accepted_proof,
             "books": {"60": {"V3_native": native}}}
    snapshots, fingerprints = [], {"native": digest(paper_path)}
    if accepted_proof.get("trial_shadow_sha256"):
        fingerprints["native_trial"] = accepted_proof["trial_shadow_sha256"]
    for name, path, field in (
        ("v5", args.forecasts / f"forecast-{day}.parquet", "forecast_sha256"),
        ("thermal", args.centers / f"centers-{day}.parquet", "price_sha256"),
    ):
        meta_path = args.forecasts / f"{day}.json" if name == "v5" else path.with_suffix(".json")
        meta = json.loads(meta_path.read_text())
        proof = digest(path)
        if (
            str(meta["round_id"]) != rid or str(meta["game_id"]) != paper["game_id"] or
            pd.Timestamp(meta["gate"]) != pd.Timestamp(paper["gate"]) or
            pd.Timestamp(meta["deadline"]) != deadline or
            pd.Timestamp(meta["server_after_book"]) >= deadline or proof != meta[field]
        ):
            raise ValueError(f"{name} snapshot gate identity or digest differs")
        df = pd.read_parquet(path)
        if not hours.equals(df.index):
            raise ValueError(f"{name} snapshot has different UTC products")
        snapshots.append(df)
        fingerprints[name] = proof
    v5, thermal = snapshots
    if not thermal.trail_hours.eq(24).all() or thermal.trail.nunique(dropna=False) != 1:
        raise ValueError("The 24-hour released carry is incomplete")
    angle = 2 * np.pi * hours.hour.to_numpy() / 24
    features = pd.DataFrame({
        "native_minus_da": center - v5.da.to_numpy(), "physical": v5.physical_spread,
        "direct": thermal.sp4, "carry": thermal.trail, "utilization": v5.util,
        "hour_sin": np.sin(angle), "hour_cos": np.cos(angle),
    }, index=hours)
    if not np.isfinite(features).all().all():
        raise ValueError("Gate features are incomplete")
    floor, ceiling = caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"]
    prices = {}
    for name, move in MOVES.items():
        shift = np.full(len(hours), move, dtype=float)
        shift[(native[0].min(axis=1) + shift < floor) | (native[1].max(axis=1) + shift > ceiling)] = 0
        prices[name] = np.round(native[:2] + shift[None, :, None], 4)
    prices["cap5"] = capped_prices(native, v5, floor, ceiling)
    return paper, payload, receipt, result, features, fingerprints, native, prices


def exact_cash(day, args):
    """Use only released curves and final official results to compute the four cash labels."""
    paper, payload, receipt, raw, features, proof, native, prices = freeze_inputs(day, args)
    result = json.loads(raw) if raw else None
    if not result or not result["score"]["pnl_complete"]:
        raise FileNotFoundError("Official result is still incomplete")
    curve_path = next(args.curves.glob(f"curves-{day}-*.parquet"))
    curves = pd.read_parquet(curve_path)
    if grade_day(paper, payload, receipt, result, curves, required=("V3_native",)) is None:
        raise FileNotFoundError("Official grade is incomplete")
    orders = order_frame(result["orders"])
    rows = []
    for i, hour in enumerate(features.index):
        own = orders[orders.delivery_utc.eq(hour)]
        base = normalize_prices(*curves.loc[curves.delivery_utc.eq(hour), CURVES].to_numpy().T)
        residual = remove_book(base, arrays(own))
        volume = native[2, i]
        settlement = own.realised_price_eur_mwh.iloc[0]
        row = {}
        for name, quotes in prices.items():
            quote, (buy, _), (sell, _) = fill_bounds(residual, (*quotes[:, i], volume, volume))
            row[f"cash_{name}"] = (buy - sell) * (settlement - quote)
            row[f"mwh_{name}"] = buy + sell
        rows.append(row)
    measured = features.join(pd.DataFrame(rows, index=features.index))
    measured["target"] = (measured.cash_up - measured.cash_down) / 2
    measured.attrs.update(proof=proof, prices={name: grid.tolist() for name, grid in prices.items()})
    return measured


def fit_date(delivery):
    """Anchor weekly refits to July 31 in simulated delivery-day time."""
    return START + pd.Timedelta(days=7 * ((delivery - START).days // 7))


def fit(labels, date):
    """Estimate the clipped paired cash response using complete D−3 and earlier dates."""
    cutoff = date - pd.Timedelta(days=3)
    train_days = [name for name in sorted(labels) if pd.Timestamp(name) <= cutoff]
    if len(train_days) < 21:
        return None
    train = pd.concat(labels[name] for name in train_days)
    cap = float(train.target.abs().quantile(0.95))
    x = StandardScaler().fit(train[FEATURES])
    ridge = Ridge(alpha=len(train) / 10).fit(x.transform(train[FEATURES]), train.target.clip(-cap, cap))
    proof = {
        "fit_date": str(date.date()), "latest_allowed": str(cutoff.date()), "days": train_days,
        "alpha": ridge.alpha, "clip_eur": cap, "mean": x.mean_.tolist(), "scale": x.scale_.tolist(),
        "intercept": float(ridge.intercept_), "coefs": ridge.coef_.tolist(),
        "train_sha256": hashlib.sha256(train.to_csv().encode()).hexdigest(),
    }
    return proof


def decide(features, proof):
    """Select one €5 shift only when the predicted absolute cash response exceeds €30."""
    pred = ((features[FEATURES].to_numpy() - proof["mean"]) / proof["scale"]) @ proof["coefs"] + proof["intercept"]
    action = np.where(pred > 30, "up", np.where(pred < -30, "down", "native"))
    return pred, action


def refresh(args, cache, end):
    """Load completed dates once and keep unreleased days out of the model."""
    for day in pd.date_range(START, end).strftime("%Y-%m-%d"):
        if day in cache:
            continue
        try:
            cache[day] = exact_cash(day, args)
        except (OSError, KeyError, ValueError, StopIteration, TypeError) as error:
            if args.seconds == 0:
                print(f"Unavailable {day}: {type(error).__name__} {error}", flush=True)


def scores(labels, papers):
    """Score only frozen actions in chronological date order against all static controls."""
    rows = []
    for day, paper in sorted(papers.items()):
        if day not in labels:
            continue
        df = labels[day]
        keys = list(paper["action"])
        if "quote_prices" in paper:
            archived = np.stack([
                np.asarray(df.attrs["prices"][action])[:, i] for i, action in enumerate(keys)
            ], axis=1)
            if (
                paper["proof"] != df.attrs["proof"]
                or not np.array_equal(archived, paper["quote_prices"])
                or pd.Timestamp(paper["capture_time"]) >= pd.Timestamp(paper["deadline"])
            ):
                raise ValueError(f"Frozen prospective prices or proof changed on {day}")
        pnl = pd.DataFrame({k: df[f"cash_{k}"] for k in (*MOVES, "cap5")})
        mwh = pd.DataFrame({k: df[f"mwh_{k}"] for k in (*MOVES, "cap5")})
        i = [pnl.columns.get_loc(k) for k in keys]
        pnl["learned"] = pnl.to_numpy()[range(24), i]
        mwh["learned"] = mwh.to_numpy()[range(24), i]
        rows.append({"day": day, "up_hours": keys.count("up"), "down_hours": keys.count("down"),
                     **pnl.sum().to_dict(), **{f"mwh_{k}": v for k, v in mwh.sum().items()}})
    return pd.DataFrame(rows)


def report(table):
    """Report fixed-cash and per-MWh stressed totals, paired tails, and honest clustered precision."""
    if table.empty:
        return
    for policy in ("learned", "cap5", "down", "up"):
        cash = table[policy]
        edge = cash - table.native
        stressed = edge - 5 * (table[f"mwh_{policy}"] - table.mwh_native)
        lo, hi = blocked_interval(edge)
        eq = np.r_[0.0, cash.cumsum()]
        print(policy, len(table), "total", round(cash.sum(), 2), "edge", round(edge.sum(), 2),
              "drop2", round(edge.sum() - edge.nlargest(2).sum(), 2), "fee5", round(stressed.sum(), 2),
              "worst", round(cash.min(), 2), "drawdown", round((np.maximum.accumulate(eq)-eq).max(), 2),
              "block90", round(lo, 2), round(hi, 2), flush=True)
    print("native", table.native.sum(), "worst", table.native.min(),
          "up/down", table.up_hours.sum(), table.down_hours.sum(), flush=True)


def run(args):
    """Replay archived gates or watch the preregistered future gates using only local files."""
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    labels = {}
    if args.score_frozen:
        books = {}
        for path in sorted(out.glob("learned-*.json")):
            book = json.loads(path.read_text())
            fit_path = out / f"fit-{fit_date(pd.Timestamp(book['day'])).date()}.json"
            if digest(fit_path) != book["fit_sha256"]:
                raise ValueError(f"Frozen model changed on {book['day']}")
            books[book["day"]] = book
            try:
                labels[book["day"]] = exact_cash(book["day"], args)
            except (FileNotFoundError, StopIteration):
                print("Awaiting release", book["day"], flush=True)
        table = scores(labels, books)
        table.to_parquet(out / "prospective.parquet", index=False)
        print(table.round(2).to_string(index=False))
        report(table)
        return
    if args.seconds == 0:
        end = pd.Timestamp(args.end)
        refresh(args, labels, end)
        models, books = {}, {}
        for day, features in labels.items():
            date = fit_date(pd.Timestamp(day))
            if date not in models:
                models[date] = fit(labels, date)
            if models[date]:
                _, action = decide(features, models[date])
                books[day] = {"action": action.tolist()}
        table = scores(labels, books)
        table.to_parquet(out / "historical.parquet", index=False)
        if labels:
            pd.concat(labels.values()).to_parquet(out / "exact-hourly.parquet")
        for name, lo, hi in (("development", "2025-08-28", "2025-09-09"),
                             ("historical_holdout", "2025-09-10", args.end)):
            print(name, flush=True)
            report(table[table.day.between(lo, hi)])
        return
    stop = time.monotonic() + args.seconds
    books = {}
    while time.monotonic() < stop:
        # This watcher never reads the SDK. Labels must already be released and locally cached.
        current = sorted(args.papers.glob("ladders-*.json"))
        if current:
            candidate = current[-1].stem.removeprefix("ladders-")
            day = pd.Timestamp(candidate)
            date = fit_date(day)
            model_path = out / f"fit-{date.date()}.json"
            path = out / f"learned-{candidate}.json"
            try:
                if fit_date(FIRST) <= day <= LAST and not model_path.exists() and day == date:
                    live = json.loads(current[-1].read_text())
                    deadline = pd.Timestamp(live["logged_deadline"])
                    refresh(args, labels, date - pd.Timedelta(days=3))
                    model = fit(labels, date)
                    now = pd.Timestamp.now(tz="UTC")
                    if model and now < deadline - pd.Timedelta(seconds=2):
                        model["capture_time"] = str(now)
                        model["deadline"] = str(deadline)
                        model_path.write_text(json.dumps(model, sort_keys=True))
                        print("Frozen fit", candidate, now, deadline, digest(model_path), len(model["days"]), flush=True)
                if FIRST <= day <= LAST and not path.exists() and model_path.exists():
                    paper, _, _, _, features, proof, _, prices = freeze_inputs(candidate, args)
                    deadline = pd.Timestamp(paper["logged_deadline"])
                    model = json.loads(model_path.read_text())
                    pred, action = decide(features, model)
                    now = pd.Timestamp.now(tz="UTC")
                    if now < deadline - pd.Timedelta(seconds=2):
                        chosen = np.stack([prices[policy][:, i] for i, policy in enumerate(action)], axis=1)
                        content = json.dumps({"day": candidate, "round_id": paper["round_id"],
                            "deadline": str(deadline), "capture_time": str(now), "proof": proof,
                            "fit_sha256": digest(model_path), "pred": pred.tolist(), "action": action.tolist(),
                            "quote_prices": chosen.tolist()}, sort_keys=True)
                        tmp = path.with_suffix(".tmp")
                        tmp.write_text(content)
                        tmp.rename(path)
                        print("Frozen", candidate, now, deadline, digest(path), flush=True)
            except (OSError, KeyError, ValueError, StopIteration, TypeError) as error:
                print("Gate unavailable", candidate, str(error), flush=True)
            refresh(args, labels, min(day - pd.Timedelta(days=2), LAST))
            books = {p.stem.removeprefix("learned-"): json.loads(p.read_text()) for p in out.glob("learned-*.json")}
            if books and set(books).issubset(labels) and day >= LAST + pd.Timedelta(days=4):
                break
        time.sleep(2)
    table = scores(labels, books)
    table.to_parquet(out / "prospective.parquet", index=False)
    report(table)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=LEDGER)
    for name in ("papers", "centers", "forecasts", "curves", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--end", default="2025-10-09")
    parser.add_argument("--score-frozen", action="store_true")
    parser.add_argument("--seconds", type=int, default=0)
    run(parser.parse_args())


if __name__ == "__main__":
    main()
