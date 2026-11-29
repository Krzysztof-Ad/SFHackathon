"""Grade the fixed evening deferral, its reverse, and actual top-three returns on matching official noon cuts."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from candidate import db
from evening_deferral import PAPER, levels
from frozen import DATA
from outer_rung import V5
from short_deferral import OUT
from v5 import digest
from v5_score import clear_many, strip

BOARD = Path("/private/tmp/sfh-top3-board")
TEAMS = ["2Good2BeTrue", "gex", "aLLMighty aLLMonds", "Els Quantre Fantàstics"]


def marks():
    """Combine archived historical levels and raw current official releases, keeping the latest revision per identical cut."""
    archive = pd.read_csv(BOARD / "field-levels.csv").set_index("cut")[TEAMS]
    archive.index = pd.to_datetime(archive.index, utc=True)
    extra = []
    for f in sorted(BOARD.glob("20??-??-??.json")):
        data = json.loads(f.read_text())
        t = pd.Timestamp(data["as_of_simulated_at"])
        if t.hour != 12 or t.minute != 0:
            continue
        row = {
            r["team_name"]: float(r["released_pnl_eur"])
            for r in data["entries"]
            if r["team_name"] in TEAMS
        }
        if len(row) == len(TEAMS):
            row["cut"] = t
            extra.append(row)
    board = pd.concat(
        [archive, pd.DataFrame(extra).set_index("cut")[TEAMS]]
    ).sort_index(kind="stable")
    return board[~board.index.duplicated(keep="last")]


def compare(f, mode):
    """Require a complete shared hourly interval and reconcile our official score to interval P&L before comparing rivals."""
    levels = marks()
    rows = []
    g = f.pivot(index="t", columns="policy", values="cash")
    actual = f[f.policy == "native"].set_index("t").official
    stress = f[f.policy == "defer_sell"].set_index("t").changed_mwh
    verified = f[f.policy == "native"].set_index("t").origin
    for i in range(1, len(levels)):
        start = levels.index[i - 1]
        end = levels.index[i]
        hours = pd.date_range(start, end, freq="h", inclusive="left")
        if len(hours) == 0 or not hours.isin(g.index).all():
            continue
        total = g.reindex(hours).sum()
        peer = levels.iloc[i] - levels.iloc[i - 1]
        own = actual.reindex(hours).sum()
        if abs(own - peer["2Good2BeTrue"]) > 3:
            raise ValueError(
                f"Own published cash differs at {end}: {own} vs {peer['2Good2BeTrue']}"
            )
        rows.append(
            dict(
                start=start,
                end=end,
                hours=len(hours),
                source_only=(verified.reindex(hours) == "presealed_inputs_only").sum(),
                native=total.native,
                defer_sell=total.defer_sell,
                reverse=total.reverse,
                stress5=total.defer_sell - 5 * stress.reindex(hours).sum(),
                official=own,
                **{k: peer[k] for k in TEAMS[1:]},
            )
        )
    if not rows:
        return
    z = pd.DataFrame(rows)
    z.to_parquet(OUT / f"peer-windows-{mode}.parquet")
    keys = ["native", "defer_sell", "reverse", "stress5", *TEAMS[1:]]
    groups = [("all", z)]
    if mode == "forward":
        groups.append(("dedicated books only", z[z.source_only == 0]))
    for month, gg in [*groups, *z.groupby(z.end.dt.strftime("%Y-%m"))]:
        if len(gg):
            print(
                "peer",
                month,
                "cuts",
                len(gg),
                "hours",
                int(gg.hours.sum()),
                gg[keys].sum().round(2).to_dict(),
                flush=True,
            )


def grade(prospective):
    """Use exact saved volumes for dedicated books; label independently sealed-input reconstruction separately."""
    reg = json.loads((PAPER / "registration.json").read_text())
    start, end = (
        (reg["start"], reg["end"]) if prospective else ("2025-07-31", "2025-11-27")
    )
    rows = []
    with db() as c:
        for d in pd.date_range(start, end, tz="UTC"):
            day = str(d.date())
            curve = DATA / f"curves-{day}-{(d+pd.Timedelta(days=1)).date()}.parquet"
            receipt = V5 / f"{day}.json"
            if not curve.exists() or not receipt.exists():
                continue
            r = json.loads(receipt.read_text())
            rid = r["round_id"]
            o = c.execute(
                "select data from results where round_id=? and complete=1", (rid,)
            ).fetchone()
            if not o:
                continue
            off = json.loads(o[0])
            if off.get("voided_by"):
                continue
            origin = "historical_gate_inputs"
            pp = PAPER / f"{day}.json"
            pr = json.loads(pp.read_text()) if pp.exists() else {}
            if prospective and pr.get("status") == "captured":
                qfile = PAPER / f"levels-{day}.parquet"
                if (
                    r["round_id"] != pr["round_id"]
                    or r["forecast_sha256"] != pr["forecast_sha256"]
                    or digest(qfile) != pr["levels_sha256"]
                    or not pd.Timestamp(reg["registered_server"])
                    < pd.Timestamp(pr["server_after_book"])
                    < pd.Timestamp(r["deadline"])
                ):
                    raise ValueError("Invalid predeadline receipt")
                q = pd.read_parquet(qfile)
                origin = "dedicated_book"
            else:
                if prospective and (
                    day != "2025-11-28"
                    or pd.Timestamp(reg["registered_server"])
                    >= pd.Timestamp(r["server_after_book"])
                ):
                    continue
                obj = levels(day, r)
                if obj is None:
                    continue
                q = obj[0]
                if prospective:
                    origin = "presealed_inputs_only"
            obs = pd.DataFrame(off["orders"])
            obs.index = pd.to_datetime(obs.delivery_utc, utc=True)
            curves = pd.read_parquet(curve).groupby("delivery_utc")
            for t, g in q.groupby(level=0):
                a = obs.loc[[t]]
                rest = strip(curves.get_group(t), a)
                settle = a.realised_price_eur_mwh.iloc[0]
                b, s, m, adj = [
                    g[k].to_numpy() for k in ["buy", "sell", "mw", "deferred_mw"]
                ]
                for name, bv, sv in [
                    ("native", m, m),
                    ("defer_sell", m, adj),
                    ("reverse", adj, m),
                ]:
                    price, bf, sf = clear_many(*rest, b, bv, s, sv)
                    net = bf - sf
                    cash = net * (settle - price)
                    if name == "native":
                        native = cash
                        nnet = net
                        p0 = price
                        b0 = bf
                        s0 = sf
                    rows.append(
                        (
                            t,
                            name,
                            origin,
                            g.eligible.iloc[0],
                            cash,
                            cash - native,
                            abs(net - nnet),
                            net,
                            bf,
                            sf,
                            (s0 - sf) * (settle - p0),
                            (bf - b0) * (settle - p0),
                            net * (p0 - price),
                            a.pnl_eur.sum(),
                        )
                    )
    if not rows:
        print("No released books")
        return
    f = pd.DataFrame(
        rows,
        columns=[
            "t",
            "policy",
            "origin",
            "eligible",
            "cash",
            "edge",
            "changed_mwh",
            "net",
            "buy",
            "sell",
            "sell_edge",
            "buy_edge",
            "impact",
            "official",
        ],
    )
    mode = "forward" if prospective else "history"
    f.to_parquet(OUT / f"evening-{mode}.parquet")
    for label, gg in [("all", f), *f.groupby(f.t.dt.strftime("%Y-%m"))]:
        for key, g in gg.groupby("policy"):
            day = g.groupby(g.t.dt.normalize()).edge.sum()
            print(
                label,
                key,
                len(day),
                "eligible, gain, less-best, changed MWh, stress5, stress15, avoided/sacrificed shorts, impact, W/L",
                np.round(
                    [
                        g.eligible.sum(),
                        day.sum(),
                        day.sum() - day.max(),
                        g.changed_mwh.sum(),
                        day.sum() - 5 * g.changed_mwh.sum(),
                        day.sum() - 15 * g.changed_mwh.sum(),
                        g.sell_edge.clip(lower=0).sum(),
                        -g.sell_edge.clip(upper=0).sum(),
                        g.impact.sum(),
                        (day > 0.005).sum(),
                        (day < -0.005).sum(),
                    ],
                    2,
                ),
                flush=True,
            )
    compare(f, mode)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["history", "forward"])
    a = p.parse_args()
    grade(a.action == "forward")
