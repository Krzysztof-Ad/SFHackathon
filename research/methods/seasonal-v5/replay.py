"""Compare V5 with native V3 at 60 MW using signed settlement feedback and gate-known calendar rules."""

import argparse
import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd


def released(ledger):
    """Return the official hourly net MW, spread and P&L for completed books."""
    rows = []
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for (raw,) in db.execute("SELECT data FROM results WHERE complete=1"):
            result = json.loads(raw)
            if not result or result.get("voided_by") or not result["orders"]:
                continue
            orders = pd.DataFrame(result["orders"])
            orders["actual_net"] = orders.filled_mw.where(orders.side.eq("buy"), -orders.filled_mw)
            orders["spread"] = orders.realised_price_eur_mwh - orders.day_ahead_price_eur_mwh
            orders.index = pd.to_datetime(orders.delivery_utc, utc=True)
            rows.append(orders.groupby(level=0).agg(actual_net=("actual_net", "sum"),
                        spread=("spread", "first"), actual_cash=("pnl_eur", "sum")))
    return pd.concat(rows).sort_index()


def panel(scores, ledger, later_scores=None):
    """Match the original V5 and V3 re-cleared books to the actual team position."""
    raw = pd.read_parquet(scores)
    if later_scores:
        raw = pd.concat([raw, pd.read_parquet(later_scores)], ignore_index=True)
    raw = raw[raw.cap.eq(60)].set_index("time")
    cols = ["pnl", "position"]
    x = raw.loc[raw.model.eq("v3_native"), cols].add_prefix("v3_").join(
        raw.loc[raw.model.eq("v5_no_trail"), cols].add_prefix("v5_"), validate="one_to_one")
    x = x.join(released(ledger), validate="one_to_one").sort_index()
    if x.isna().any().any() or not x.groupby(x.index.date).size().eq(24).all():
        raise ValueError("Missing comparable score or official product")
    for p in ("v3", "v5"):
        q = x[p+"_position"]
        feedback = -0.0187 * q * (q - x.actual_net)
        x[p+"_fb1"] = x[p+"_pnl"] + feedback
        x[p+"_fb2"] = x[p+"_pnl"] + 2 * feedback
    x["dq"] = x.v5_position - x.v3_position
    x["execution"] = x.v5_fb1 - x.v3_fb1 - x.dq*x.spread
    return x


def routes(x, archive):
    """Transport past hourly position differences onto the archived month or quarter spread."""
    a = pd.read_parquet(archive)
    a.index = pd.to_datetime(a.delivery_utc, utc=True)
    a = a[a.index.year == 2024]
    x["month"] = False
    x["quarter"] = False
    for variant in ("month", "quarter"):
        profile = a.spread_eur_mwh.groupby([getattr(a.index, variant), a.index.hour]).mean()
        for d in x.index.normalize().unique():
            if d < pd.Timestamp("2025-10-01", tz="UTC"):
                continue
            prior = x[x.index < d - pd.Timedelta(days=1)]
            book = prior.groupby(prior.index.hour)[["dq", "execution"]].mean()
            value = (book.dq * profile.loc[getattr(d, variant)] + book.execution).sum()
            x.loc[x.index.normalize() == d, variant] = value > 0
    return x


def cash(x, use_v5):
    """Report cumulative cash and matched comparator penalties for a selected full-day book."""
    choose = np.broadcast_to(use_v5, len(x))
    out = {}
    for k in ("pnl", "fb1", "fb2"):
        sel = np.where(choose, x["v5_"+k], x["v3_"+k])
        out[k] = sel.sum()
        for parent in ("v3", "v5"):
            diff = sel - x[parent+"_"+k]
            out[k+"_vs_"+parent] = diff.sum()
            if k == "fb1":
                switched = choose if parent == "v3" else ~choose
                out["stress_vs_"+parent] = diff.sum() - 5 * x.dq.abs()[switched].sum()
    return dict(days=len(x)//24, v5_days=choose.sum()//24, **out)


def peer_table(x, boards):
    """Sum matched full noon windows and record the final score after replacing our published cash."""
    days = {}
    for f in boards.glob("????-??-??.json"):
        b = json.loads(f.read_text())
        t = pd.Timestamp(b["as_of_simulated_at"])
        days[t] = {e["team_name"]: e["released_pnl_eur"] for e in b["entries"]}
    rows = []
    for end in sorted(days):
        start = end - pd.Timedelta(days=1)
        idx = pd.date_range(start, end, freq="h", inclusive="left")
        if start not in days or not idx.isin(x.index).all():
            continue
        z = x.loc[idx]
        actual = days[end]["2Good2BeTrue"] - days[start]["2Good2BeTrue"]
        if abs(actual - z.actual_cash.sum()) > 3:
            continue
        peers = {k: p-days[start][k] for k,p in days[end].items()}
        cutoff = sorted(days[end].values(), reverse=True)[2] - sorted(days[start].values(), reverse=True)[2]
        for name in ("v3", "v5", "month", "quarter"):
            choice = z[name] if name in ("month","quarter") else name == "v5"
            net = np.where(choice, z.v5_fb1, z.v3_fb1).sum()
            rows.append(dict(end=str(end.date()), policy=name, cash=net, actual=actual,
                             third=cutoff, gex=peers["gex"], els=peers["Els Quantre Fantàstics"],
                             gaians=peers["Gaians"], allm=peers["aLLMighty aLLMonds"]))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("scores", "ledger", "archive_prices", "boards", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--later-scores", type=Path)
    args = p.parse_args()
    x = routes(panel(args.scores, args.ledger, args.later_scores), args.archive_prices)
    monthly = [dict(month=k, **cash(z, True)) for k,z in x.groupby(x.index.strftime("%Y-%m"))]
    pd.DataFrame(monthly).to_csv(args.output/"monthly.csv", index=False, float_format="%.4f")
    x = x.loc["2025-10-01":]
    results = []
    for period, cohort in (("original", x.loc[:"2026-02-16"]), ("later", x.loc["2026-02-17":])):
        if len(cohort):
            for n in ("v3", "v5", "month", "quarter"):
                choice = cohort[n] if n in ("month", "quarter") else n == "v5"
                results.append(dict(period=period, policy=n, **cash(cohort, choice)))
    pd.DataFrame(results).to_csv(args.output/"results.csv", index=False, float_format="%.4f")
    peer_table(x,args.boards).to_csv(args.output/"peers.csv", index=False, float_format="%.4f")
