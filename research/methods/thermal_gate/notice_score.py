"""Check thermal-error forecast accuracy and paired changes in V3/V5 EUR on reinsertion-verified official curves."""

import argparse
import json
import pickle
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, r2_score
from candidate import db, gates, v
from frozen import DATA
from native_shadow import native_arrays, trial_shadow
from notice_feed import ROOT
from notice_routing import NATIVE, v5_correct
from v5 import OUT as V5, block, digest, orders
from v5_score import clear_many, strip


def metrics(f):
    """Compare the two identical thermal heads with and without notices on complete realized MW labels."""
    f = f.dropna(subset=["actual_th"])
    f = f[f.groupby(f.index.normalize()).actual_th.transform("count").eq(24)]
    for label, g in [*f.groupby(f.index.to_period("Q").astype(str)), ("all", f)]:
        if len(g) < 2:
            continue
        print(
            label,
            len(g),
            "baseline / notice MAE MW; R2; corr; mean abs V3 shift",
            np.round(
                [
                    mean_absolute_error(g.actual_th, g[k])
                    for k in ["plain_th", "notice_th"]
                ]
                + [r2_score(g.actual_th, g[k]) for k in ["plain_th", "notice_th"]]
                + [g.actual_th.corr(g[k]) for k in ["plain_th", "notice_th"]]
                + [g.v3_shift.abs().mean()],
                4,
            ),
        )


def paper_inputs(day, prospective, all_signals, v3):
    """Load independent predeadline books or reconstruct baseline/corrected limits using archived daily information."""
    d = day.date()
    if prospective:
        path = ROOT / "forward" / f"{d}.json"
        if not path.exists():
            return
        stamp = json.loads(path.read_text())
        lev = path.with_name(f"orders-{d}.parquet")
        if digest(lev) != stamp["orders_sha256"] or pd.Timestamp(
            stamp["server_after_orders"]
        ) >= pd.Timestamp(stamp["deadline"]):
            raise ValueError("Invalid notice paper receipt")
        levels = pd.read_parquet(lev)
        native_file = NATIVE / f"ladders-{d}.json"
        if native_file.exists():
            baseline = json.loads(native_file.read_text())
            shadow = trial_shadow(
                stamp["round_id"],
                baseline["incumbent_acceptance"]["accepted_at"],
                stamp["deadline"],
            )
            if shadow:
                buy, sell, size = native_arrays(
                    shadow, pd.DatetimeIndex(levels.index.get_level_values(0).unique())
                )
                if not all(
                    np.array_equal(levels[key].to_numpy(), expected.ravel())
                    for key, expected in [
                        ("v3_buy", buy),
                        ("v3_sell", sell),
                        ("v3_mw", size),
                    ]
                ):
                    # The registered V3 pair used a mixed incumbent. Its independently saved V5 pair is still valid.
                    levels = levels.drop(columns=[c for c in levels if "v3" in c])
        return (
            levels,
            stamp["round_id"],
            int(stamp["order_constraints"]["max_buy_mw_per_product"]),
        )
    idx = pd.date_range(day, periods=24, freq="h")
    if not idx.isin(all_signals.index).all():
        return
    sig = all_signals.loc[idx]
    round_id = None
    if idx.isin(v3.index).all():
        # Preserve the exact V3 original or registered full shadow prices even on mixed-price trial days.
        native = v3.loc[idx]
        bs = native.limit_buy.to_numpy()[:, None]
        ss = native.limit_sell.to_numpy()[:, None]
        size = np.ones_like(bs) * 20
        cap, nr = 20, 1
    else:
        source = NATIVE / f"ladders-{d}.json"
        if not source.exists():
            return
        native = json.loads(source.read_text())
        round_id = native["round_id"]
        cap = int(native["order_constraints"]["max_buy_mw_per_product"])
        nr = int(native["order_constraints"]["max_orders_per_side_per_product"])
        bs, ss, size = next(
            books for k, books in native["books"].items() if float(k) == cap
        )["V3_native"]
        bs, ss, size = (np.asarray(a) for a in [bs, ss, size])
    index = pd.MultiIndex.from_product([idx, range(nr)], names=["delivery_utc", "rung"])
    out = pd.DataFrame(
        dict(
            v3_buy=bs.ravel(),
            v3_sell=ss.ravel(),
            v3_mw=size.ravel(),
            notice_v3_buy=(bs + sig.v3_shift.to_numpy()[:, None])
            .clip(-500, 1200)
            .round(4)
            .ravel(),
            notice_v3_sell=(ss + sig.v3_shift.to_numpy()[:, None])
            .clip(-500, 1200)
            .round(4)
            .ravel(),
        ),
        index=index,
    )
    path = V5 / "retrospective" / f"{d}.parquet"
    if not path.exists():
        path = V5 / "forward" / f"forecast-{d}.parquet"
    if path.exists():
        f = pd.read_parquet(path)
        ref = orders(f, cap, nr)
        thermal = pickle.loads(
            (V5 / "fits" / str(block(day).date()) / "model.pkl").read_bytes()
        )[2].coef_[3]
        changed = orders(v5_correct(f, sig, thermal), cap, nr)
        for k in ["buy", "sell", "mw"]:
            out["v5_" + k] = ref[k]
        out["notice_v5_buy"] = changed.buy
        out["notice_v5_sell"] = changed.sell
    return out, round_id, cap


def grade(start, end, prospective):
    with db() as conn:
        results = [
            json.loads(r[0])
            for r in conn.execute("select data from results where complete=1")
        ]
    actual = {}
    for r in results:
        if not r["orders"] or r.get("voided_by"):
            continue
        f = pd.DataFrame(r["orders"])
        f["stamp"] = pd.to_datetime(f.delivery_utc, utc=True)
        actual[f.stamp.iloc[0].normalize()] = (r["round_id"], f.groupby("stamp"))
    signals = pd.read_parquet(ROOT / "reconstructed.parquet")
    sf = pd.read_parquet(DATA / "scores-forward.parquet")
    v3 = sf[(sf.method == "curves") & (sf.name == "v3")].set_index("t")
    sh = pd.read_parquet(DATA / "scores-history.parquet")
    v3 = pd.concat([sh[(sh.method == "curves") & (sh.name == "v3")].set_index("t"), v3])
    if prospective:
        h, _ = gates()
        target = h.thermal_available_mw - h.thermal_announced_mw
        preds = []
        for p in (ROOT / "forward").glob("signals-*.parquet"):
            if (p.with_name(p.name[8:]).with_suffix(".json")).exists():
                preds.append(pd.read_parquet(p))
        if preds:
            metrics(
                pd.concat(preds).assign(actual_th=target).sort_index().loc[start:end]
            )
    else:
        metrics(signals.loc[start:end])
    records = []
    for day in pd.date_range(start, end, tz="UTC"):
        curve = (
            DATA / f"curves-{day.date()}-{(day+pd.Timedelta(days=1)).date()}.parquet"
        )
        if day not in actual or not curve.exists():
            continue
        obj = paper_inputs(day, prospective, signals, v3)
        if obj is None:
            continue
        out, rid, cap = obj
        real_rid, official = actual[day]
        if rid is not None and rid != real_rid:
            raise ValueError("Official and frozen-book round differ")
        curves = pd.read_parquet(curve).groupby("delivery_utc")
        for t, levels in out.groupby(level=0):
            got = official.get_group(t)
            res = strip(curves.get_group(t), got)
            settle = got.realised_price_eur_mwh.iloc[0]
            for base in ["v3", "v5"]:
                if base + "_mw" not in levels:
                    continue
                for name in [base, "notice_" + base]:
                    size = levels[base + "_mw"].to_numpy()
                    p, b, s = clear_many(
                        *res,
                        levels[name + "_buy"].to_numpy(),
                        size,
                        levels[name + "_sell"].to_numpy(),
                        size,
                    )
                    records.append(
                        (t, cap, name, (b - s) * (settle - p), b + s, p, b - s)
                    )
    if not records:
        print("No paired fully released auction")
        return
    df = pd.DataFrame(
        records, columns=["time", "cap", "name", "pnl", "mwh", "clearing", "position"]
    )
    df.to_parquet(
        ROOT
        / ("scores-forward.parquet" if prospective else "scores-reconstructed.parquet")
    )
    for cap, g in df.groupby("cap"):
        daily = g.pivot_table(
            index=g.time.dt.normalize(), columns="name", values="pnl", aggfunc="sum"
        )
        for base in ["v3", "v5"]:
            if base not in daily:
                continue
            n = "notice_" + base
            d = daily[[base, n]].dropna()
            delta = d[n] - d[base]
            left, right = np.array_split(delta.to_numpy(), 2)
            a = g[g.name == base]
            b = g[g.name == n]
            print(
                cap,
                base,
                len(d),
                "range",
                d.index.min().date(),
                d.index.max().date(),
                "raw / notice / delta / early / late / minus-best / median delta / original worst / notice worst / stress5 delta / wins",
                np.round(
                    [
                        d[base].sum(),
                        d[n].sum(),
                        delta.sum(),
                        left.sum(),
                        right.sum(),
                        delta.sum() - delta.max(),
                        delta.median(),
                        d[base].min(),
                        d[n].min(),
                        delta.sum() - 5 * (b.mwh.sum() - a.mwh.sum()),
                        (delta > 0.01).sum(),
                    ],
                    2,
                ),
                flush=True,
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start", required=True)
    p.add_argument("--end", required=True)
    p.add_argument("--prospective", action="store_true")
    a = p.parse_args()
    grade(a.start, a.end, a.prospective)
