"""Compare the fixed ±€10 V5.2 paper with ΔMW stresses and each named public leader on exactly shared noon releases."""

import json

import numpy as np
import pandas as pd

from candidate import db
from evening_grade import BOARD, TEAMS, marks
from v52 import OUT
from v52_watch import PAPER
from v5 import digest

FWD_END = "2025-12-12"


def loads(forward):
    """Return matched hourly paper and official cash; skip every day lacking its original predeadline V5.2 receipt."""
    mode = "forward" if forward else "historical"
    if forward:
        f = pd.read_parquet(OUT / "scores-forward.parquet")
        f = f[
            (f.t < pd.Timestamp(FWD_END, tz="UTC") + pd.Timedelta(days=1))
            & f.policy.isin(["native", "base10", "v5210"])
        ].copy()
        f["net"] = f.buy - f.sell
        sources = []
        start = json.loads((PAPER / "registration.json").read_text())["first"]
        for date in pd.date_range(start, FWD_END, tz="UTC"):
            day = str(date.date())
            rfile = PAPER / f"{day}.json"
            status = "missing"
            if rfile.exists():
                r = json.loads(rfile.read_text())
                status = r["status"]
                if status == "captured":
                    for name, tag in [
                        ("levels", "levels_sha256"),
                        ("forecast", "forecast_sha256"),
                    ]:
                        if digest(PAPER / f"{name}-{day}.parquet") != r[tag]:
                            raise ValueError("Corrupt signed artifact")
                    if pd.Timestamp(r["server_after_book"]) >= pd.Timestamp(
                        r["deadline"]
                    ):
                        raise ValueError("Late candidate")
                    if sum(f.t.dt.normalize() == date) != 72:
                        raise ValueError("Incomplete released 60 MW day")
                elif (f.t.dt.normalize() == date).any():
                    raise ValueError("Backfilled unregistered day")
            if status != "captured" and (f.t.dt.normalize() == date).any():
                raise ValueError("Hour scored without a receipt")
            sources.append((day, status))
        print(
            "coverage",
            sources[0][0],
            sources[-1][0],
            "gaps",
            [d for d, s in sources if s != "captured"],
        )
    else:
        f = pd.read_parquet(OUT / "hourly.parquet")
        f = f[
            (f.method == "native") | ((f.cap == 10) & f.method.isin(["base", "v52"]))
        ].copy()
        f["policy"] = f.method.map(
            {"native": "native", "base": "base10", "v52": "v5210"}
        )
    z = f.pivot(index="t", columns="policy", values="cash")
    n = f.pivot(index="t", columns="policy", values="net")
    pr = f.pivot(index="t", columns="policy", values="price")
    z["spread"] = f[f.policy == "native"].set_index("t").settle - pr.native
    z["candidate_net"] = n.v5210
    for ref in ["native", "base10"]:
        dx = n.v5210 - n[ref]
        z["mwh_" + ref] = dx.abs()
        z["signed_" + ref] = dx
        z["impact_" + ref] = n.v5210 * (pr[ref] - pr.v5210)
        z["delta_" + ref] = z.v5210 - z[ref]
    actual = []
    with db() as c:
        for date in sorted(z.index.normalize().unique()):
            if forward:
                r = json.loads((PAPER / f"{date.date()}.json").read_text())
            else:
                r = json.loads(
                    (OUT.parent / "v5/forward" / f"{date.date()}.json").read_text()
                )
            ob = json.loads(
                c.execute(
                    "select data from results where complete=1 and round_id=?",
                    (r["round_id"],),
                ).fetchone()[0]
            )
            if ob.get("voided_by"):
                raise ValueError("Voided timestamp")
            a = pd.DataFrame(ob["orders"])
            a.index = pd.to_datetime(a.delivery_utc, utc=True)
            actual.append(a.pnl_eur.groupby(level=0).sum())
    z["actual"] = pd.concat(actual)
    if z.isna().any().any():
        raise ValueError("Incomplete hourly pairing")
    z.to_parquet(OUT / f"leaders-{mode}-hours.parquet")
    return z


def windows(z):
    """Subsample adjacent original public levels only when all 24/48 source hours exist and team cash reconciles."""
    m = marks()
    w = []
    for i in range(1, len(m)):
        t0, t1 = m.index[i - 1 : i + 1]
        h = pd.date_range(t0, t1, freq="h", inclusive="left")
        if not h.isin(z.index).all():
            continue
        s = z.loc[h].sum()
        p = m.iloc[i] - m.iloc[i - 1]
        if abs(s.actual - p[TEAMS[0]]) > 3:
            raise ValueError("Reinsertion/official board own return differs")
        w.append(
            dict(
                start=t0,
                end=t1,
                hours=len(h),
                spread=s.spread / len(h),
                actual=s.actual,
                **{
                    k: s[k]
                    for k in [
                        "native",
                        "base10",
                        "v5210",
                        "mwh_native",
                        "mwh_base10",
                        "delta_native",
                        "delta_base10",
                    ]
                },
                **p[TEAMS[1:]].to_dict(),
            )
        )
    return pd.DataFrame(w).set_index("end")


def summarize(z, w, mode):
    """Report full days and public releases, concentration, worst-day and paired net-volume stress at both doses."""
    tr = {
        "all": w,
        "early": w.iloc[: (len(w) + 1) // 2],
        "late": w.iloc[(len(w) + 1) // 2 :],
    }
    co = []
    for label, g in tr.items():
        sm = g.sum(numeric_only=True)
        row = dict(
            scope=mode,
            group=label,
            n=len(g),
            start=str(g.start.min()),
            end=str(g.index.max()),
            hours=int(sm.hours),
            **{k: sm[k] for k in ["native", "base10", "v5210", "actual", *TEAMS[1:]]},
        )
        for k in ["native", "base10"]:
            d = g.v5210 - g[k]
            mw = sm["mwh_" + k]
            row.update(
                {
                    k + "_delta": d.sum(),
                    k + "_exbest": d.sum() - d.max(),
                    k + "_stress5": d.sum() - 5 * mw,
                    k + "_stress15": d.sum() - 15 * mw,
                    k + "_mw": mw,
                    k + "_wins": int((d > 0.005).sum()),
                }
            )
        for team in TEAMS[1:]:
            row[team + "_gap"] = sm.v5210 - sm[team]
            row[team + "_wins"] = int((g.v5210 > g[team]).sum())
        row["rank_of_four"] = 1 + sum(sm[k] > sm.v5210 for k in TEAMS[1:])
        co.append(row)
    d = z.groupby(z.index.normalize()).sum()
    d["mean_spread"] = d.spread / 24
    print(
        mode,
        "full days",
        len(d),
        "native, base10, v52, worst",
        d[["native", "base10", "v5210"]].sum().round(2).to_dict(),
        d[["native", "base10", "v5210"]].min().round(2).to_dict(),
    )
    for name, x in [
        ("all", d),
        ("early", d.iloc[: (len(d) + 1) // 2]),
        ("late", d.iloc[(len(d) + 1) // 2 :]),
        ("<=0", d[d.mean_spread <= 0]),
        ("0..10", d[(d.mean_spread > 0) & (d.mean_spread <= 10)]),
        (">10", d[d.mean_spread > 10]),
    ]:
        for ref in ["native", "base10"]:
            delta = x["delta_" + ref]
            turn = x["mwh_" + ref]
            print(
                mode,
                name,
                len(x),
                ref,
                "gain, lessbest, median, worst relative, W, stress5/15, impact",
                np.round(
                    [
                        delta.sum(),
                        delta.sum() - delta.max(),
                        delta.median(),
                        delta.min(),
                        (delta > 0.005).sum(),
                        delta.sum() - 5 * turn.sum(),
                        delta.sum() - 15 * turn.sum(),
                        x["impact_" + ref].sum(),
                    ],
                    2,
                ),
            )
    tab = pd.DataFrame(co)
    tab.to_csv(OUT / f"leaders-{mode}-summary.csv", index=False)
    w.to_csv(OUT / f"leaders-{mode}-windows.csv")
    d.to_csv(OUT / f"leaders-{mode}-days.csv")
    if mode == "forward":
        levels = json.loads((BOARD / f"{FWD_END}.json").read_text())["entries"]
        own = next(a for a in levels if a["team_name"] == TEAMS[0])
        stake = own["released_pnl_eur"] + w.v5210.sum() - w.actual.sum()
        rank = 1 + sum(
            a["released_pnl_eur"] > stake for a in levels if a["team_name"] != TEAMS[0]
        )
        print(
            "Cumulative rank sensitivity",
            own["rank"],
            rank,
            stake,
            levels[2]["released_pnl_eur"] - stake,
        )
    print(tab.T.to_string(header=False))
    return tab


if __name__ == "__main__":
    for forward in [False, True]:
        z = loads(forward)
        w = windows(z)
        summarize(z, w, "forward" if forward else "historical")
