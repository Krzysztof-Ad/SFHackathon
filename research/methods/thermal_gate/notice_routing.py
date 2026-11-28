"""Fit matched thermal-only heads with and without published notices and pre-register V3/V5 incremental books."""

import argparse
import json
import pickle
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.linear_model import LinearRegression
from threadpoolctl import threadpool_limits
from candidate import ARCHIVE, DAY, HOUR, frozen_training, gates, v
from connection import connect
from frozen import DATA, load_model
from notice_feed import ROOT, normalized, fetch, cached
from physical import error
from v5 import inputs, digest, orders, block, OUT as V5

NATIVE = (
    Path.home()
    / ".local/state/sfhackathon/research/auction-allocation-20261128/phase3-paper"
)
CUTOFF = pd.Timestamp("2024-12-31T12:00Z")
NAMES = [
    "ending_18h_mw",
    "ending_6h_mw",
    "unavail_gate_mw",
    "unavail_revised_mw",
    "unplanned_active_mw",
]


def notice_features(notices, idx):
    """Use latest pre-gate version per event before interval filtering; sum returned and active capacity in MW."""
    f = notices.sort_values(["event_id", "version"]).copy()
    first = f.drop_duplicates("event_id").set_index("event_id")
    short = (first.start_utc - first.published_utc) <= 48 * HOUR
    f["short"] = f.event_id.map(short)
    result = []
    for day in idx.normalize().unique():
        products = idx[idx.normalize() == day]
        latest = f[f.published_utc <= day - 12 * HOUR].drop_duplicates(
            "event_id", keep="last"
        )
        # First select version, then include active intervals and returns up to 18 hours before earliest product.
        latest = latest[
            (latest.end_utc >= products.min() - 18 * HOUR)
            & (latest.start_utc <= products.max())
        ]
        t = products.asi8[:, None]
        end = latest.end_utc.array.asi8[None, :]
        active = (latest.start_utc.array.asi8[None, :] <= t) & (t < end)
        age = t - end
        mw = latest.unavailable_mw.to_numpy()
        vals = [
            ((age >= 0) & (age <= 18 * HOUR.value)) @ mw,
            ((age >= 0) & (age <= 6 * HOUR.value)) @ mw,
            active @ mw,
            (active & (latest.version.to_numpy() > 1)) @ mw,
            (active & latest.short.to_numpy(dtype=bool)) @ mw,
        ]
        result.append(pd.DataFrame(dict(zip(NAMES, vals)), index=products))
    return pd.concat(result).reindex(idx)


def fit():
    """Freeze two identically specified archive-only thermal models, changing only the five notice features."""
    dest = ROOT / "fit"
    dest.mkdir(exist_ok=True, parents=True, mode=0o700)
    if (dest / "receipt.json").exists():
        return
    h, _ = frozen_training("physical")
    h = h[h.index < CUTOFF.normalize() + DAY].copy()
    notices = normalized(pd.read_parquet(ARCHIVE / "thermal_notices"))
    x = inputs(h, h)
    extra = notice_features(notices, h.index)
    err = error(h)
    yy = h[v.SETTLE] - h[v.CLEAR]
    keep = (h.index < CUTOFF) & err.th.notna()
    full = keep & err.notna().all(axis=1) & yy.notna()
    target = err.th
    law = LinearRegression().fit(err[full], yy[full])
    prototype = load_model("physical.pkl")[1]["th"]
    pairs = []
    for panel in [x, x.join(extra)]:
        pairs.append(tuple(clone(m).fit(panel[keep], target[keep]) for m in prototype))
    file = dest / "models.pkl"
    file.write_bytes(pickle.dumps((pairs, tuple(x.columns), float(law.coef_[3]))))
    panels = x.join(extra).assign(th_label=target, spread_label=yy)[keep]
    panels.to_parquet(dest / "training.parquet")
    proof = dict(
        cutoff=str(CUTOFF),
        last=str(h.index[keep].max()),
        train_rows=int(keep.sum()),
        model_sha256=digest(file),
        train_sha256=digest(dest / "training.parquet"),
        thermal_law_eur_per_mw=float(law.coef_[3]),
    )
    (dest / "receipt.json").write_text(json.dumps(proof, indent=2))
    print(proof, flush=True)


def model():
    proof = json.loads((ROOT / "fit/receipt.json").read_text())
    p = ROOT / "fit/models.pkl"
    if digest(p) != proof["model_sha256"]:
        raise ValueError("Thermal heads changed")
    return pickle.loads(p.read_bytes()), proof


def estimate(x, extra, models):
    """Return the paired MW predictions and V3 price correction with a pre-fixed ±€5/MWh cap."""
    pairs, columns, law = models
    x = x.loc[:, columns]
    preds = [
        (a.predict(features) + b.predict(features)) / 2
        for (a, b), features in zip(pairs, [x, x.join(extra)], strict=True)
    ]
    out = extra.copy()
    out["plain_th"] = preds[0]
    out["notice_th"] = preds[1]
    out["delta_mw"] = out.notice_th - out.plain_th
    out["v3_shift"] = (out.delta_mw * law).clip(-5, 5)
    return out


def v5_correct(v5, signals, coefficient):
    """Change only the thermal-error contribution inside the original V5 trail, beta and reach."""
    weight = np.where(v5.trail_hours >= 18, 0.75, 1.0)
    return v5.assign(
        center=v5.da
        + ((v5.spread + weight * coefficient * signals.delta_mw) / 0.45).clip(-35, 35)
    )


def market_features(h, day):
    ctx = h[(h.index >= day - 45 * DAY) & (h.index < day)].copy()
    ctx.loc[
        ctx.index >= day - 12 * HOUR,
        [v.SETTLE, "demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"],
    ] = np.nan
    idx = pd.date_range(day, periods=24, freq="h")
    return inputs(h.loc[idx], ctx)


def replay():
    """Reconstruct only dates with complete neighboring notice feeds, keeping later revisions outside the gate."""
    h, _ = gates()
    notices = cached()
    m, _ = model()
    covered = set()
    for source in ["backfill", "gate"]:
        for path in (ROOT / source).glob("*.json"):
            raw = json.loads(path.read_text())
            covered.update(
                pd.date_range(
                    raw["lo"], raw["hi"], freq="D", inclusive="left", tz="UTC"
                )
            )
    covered.add(pd.Timestamp("2024-12-31", tz="UTC"))
    days = sorted(
        d
        for d in covered
        if d - DAY in covered and d.year == 2025 and d < h.index.max().normalize()
    )
    idx = pd.DatetimeIndex(
        [t for d in days for t in pd.date_range(d, periods=24, freq="h")]
    )
    if len(idx) == 0:
        return
    extra = notice_features(notices, idx)
    historical = inputs(h, h)
    frames = []
    for day in days:
        path = DATA / "gate-inputs" / f"hourly-{day.date()}.parquet"
        index = pd.date_range(day, periods=24, freq="h")
        xx = (
            market_features(pd.read_parquet(path), day)
            if path.exists()
            else historical.reindex(index)
        )
        frames.append(estimate(xx, extra.loc[index], m))
    combined = pd.concat(frames)
    combined["actual_th"] = error(h).th.reindex(combined.index)
    combined.to_parquet(ROOT / "reconstructed.parquet")


def live():
    """Record both paired V3 and V5 books for the official cap after a round-matched notice feed and status check."""
    m, fit_proof = model()
    dest = ROOT / "forward"
    dest.mkdir(exist_ok=True, parents=True, mode=0o700)
    with connect(timeout=3, max_retries=0) as client:
        while True:
            try:
                entries = sorted(NATIVE.glob("ladders-*.json"))
                if entries:
                    source = entries[-1]
                    base = json.loads(source.read_text())
                    day = pd.Timestamp(source.stem[8:], tz="UTC")
                    file = dest / f"{day.date()}.json"
                    v5receipt = V5 / "forward" / f"{day.date()}.json"
                    if (
                        not file.exists()
                        and v5receipt.exists()
                        and pd.Timestamp.now(tz="UTC")
                        < pd.Timestamp(base["logged_deadline"])
                        - pd.Timedelta(seconds=2)
                    ):
                        other = json.loads(v5receipt.read_text())
                        if other["round_id"] != base["round_id"]:
                            raise ValueError("Registered bases do not match")
                        rows, feed = fetch(client, day - DAY, day + DAY, ROOT / "gate")
                        if str(feed["game_id"]) != base["game_id"] or pd.Timestamp(
                            feed["as_of_simulated_at"]
                        ) != pd.Timestamp(base["gate"]):
                            raise ValueError("Notice feed belongs to another gate")
                        if str(feed["as_of_round_id"]) != base["round_id"]:
                            raise ValueError(
                                "Notice feed round differs from registered baseline"
                            )
                        features_path = (
                            DATA / "gate-inputs" / f"hourly-{day.date()}.parquet"
                        )
                        x = market_features(pd.read_parquet(features_path), day)
                        sig = estimate(x, notice_features(rows, x.index), m)
                        cap = int(base["order_constraints"]["max_buy_mw_per_product"])
                        nr = int(
                            base["order_constraints"]["max_orders_per_side_per_product"]
                        )
                        native = np.asarray(
                            next(
                                books
                                for k, books in base["books"].items()
                                if float(k) == cap
                            )["V3_native"]
                        )
                        lev = V5 / "forward" / f"orders-{day.date()}.parquet"
                        fpath = V5 / "forward" / f"forecast-{day.date()}.parquet"
                        if (
                            digest(lev) != other["orders_sha256"]
                            or digest(fpath) != other["forecast_sha256"]
                        ):
                            raise ValueError("V5 base checksum differs")
                        f = pd.read_parquet(fpath)
                        ref = pd.read_parquet(lev)
                        thermal_coef = pickle.loads(
                            (
                                V5 / "fits" / str(block(day).date()) / "model.pkl"
                            ).read_bytes()
                        )[2].coef_[3]
                        routed = orders(v5_correct(f, sig, thermal_coef), cap, nr)
                        shift = sig.v3_shift.to_numpy()[:, None]
                        out = ref.rename(columns={c: "v5_" + c for c in ref})
                        for key, vals in [
                            ("v3_buy", native[0]),
                            ("v3_sell", native[1]),
                            ("v3_mw", native[2]),
                            (
                                "notice_v3_buy",
                                (native[0] + shift).clip(-500, 1200).round(4),
                            ),
                            (
                                "notice_v3_sell",
                                (native[1] + shift).clip(-500, 1200).round(4),
                            ),
                        ]:
                            out[key] = vals.ravel()
                        out["notice_v5_buy"] = routed.buy
                        out["notice_v5_sell"] = routed.sell
                        sigfile = dest / f"signals-{day.date()}.parquet"
                        quotes = dest / f"orders-{day.date()}.parquet"
                        sig.to_parquet(sigfile)
                        out.to_parquet(quotes)
                        after = client.get_game_status()
                        if (
                            str(after["current_round"]["id"]) == base["round_id"]
                            and after["current_round"]["state"] == "open"
                            and after["server_time"]
                            < pd.Timestamp(base["logged_deadline"])
                        ):
                            raw = dict(
                                round_id=base["round_id"],
                                game_id=base["game_id"],
                                day=str(day.date()),
                                gate=base["gate"],
                                order_constraints=base["order_constraints"],
                                deadline=base["logged_deadline"],
                                server_after_orders=str(after["server_time"]),
                                signals_sha256=digest(sigfile),
                                orders_sha256=digest(quotes),
                                notice_round=str(feed["as_of_round_id"]),
                                notice_feed_sha256=digest(
                                    ROOT
                                    / "gate"
                                    / f"{(day-DAY).date()}-{(day+DAY).date()}.parquet"
                                ),
                                inputs_sha256=digest(features_path),
                                pricing_code_sha256=digest(Path(__file__)),
                                native_receipt=digest(source),
                                v5_receipt=digest(v5receipt),
                                model_sha256=fit_proof["model_sha256"],
                            )
                            tmp = file.with_suffix(".pending")
                            tmp.write_text(json.dumps(raw, indent=2))
                            tmp.replace(file)
                            print(
                                "notice correction",
                                day.date(),
                                after["server_time"],
                                flush=True,
                            )
            except Exception as e:
                print(type(e).__name__, str(e), flush=True)
            time.sleep(1.25)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["fit", "replay", "live"])
    a = p.parse_args()
    with threadpool_limits(limits=1):
        {"fit": fit, "replay": replay, "live": live}[a.action]()
