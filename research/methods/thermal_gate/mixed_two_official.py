"""Verify accepted bounded 8+2 trial orders and independently re-clear their frozen native shadow."""

import argparse
from collections import Counter
import json

import pandas as pd

from candidate import db
from frozen import DATA
from mixed_two import V5
from native_shadow import TRIALS
from v5 import digest
from v5_score import clear_many, strip


def key(o):
    """Normalize SDK and JSON timestamps to compare each order and its multiplicity."""
    return (
        pd.Timestamp(o["delivery_utc"]),
        o["side"],
        float(o["price_eur_mwh"]),
        float(o["volume_mw"]),
    )


def verify(trial_id):
    """Verify all acknowledged books in this trial and return their released paired hourly results."""
    folder = TRIALS / trial_id
    hours = []
    with db() as conn:
        reservations = conn.execute(
            "select t.round_id,r.state,r.payload,r.evidence from trial_rounds t left join rounds r using(round_id) where t.trial_id=?",
            (trial_id,),
        ).fetchall()
        print("reservations", len(reservations), flush=True)
        for rid, state, payload, evidence in reservations:
            if state != "accepted":
                print(rid, state, flush=True)
                continue
            audit = json.loads((folder / f"{rid}.json").read_text())
            sent = json.loads(payload)
            ack = json.loads(evidence)
            if pd.Timestamp(audit["captured"]) >= pd.Timestamp(ack["accepted_at"]):
                raise ValueError("Shadow was recorded after acceptance")
            original = audit["full_v3"]
            selected = audit["orders"]
            if not (
                rid == ack["round_id"] == audit["round_id"]
                and sent["submission_id"] == ack["submission_id"]
                and len(selected) == len(original) == ack["order_count"] == 480
                and [key(x) for x in selected] == [key(x) for x in sent["orders"]]
            ):
                raise ValueError("Audit differs from accepted receipt")
            if audit["policy"] != "60mw_v5_mixed_two_native" or not audit[
                "incumbent_release"
            ].startswith("f0b3bba"):
                raise ValueError("Unexpected trial policy or incumbent")
            day = pd.Timestamp(original[0]["delivery_utc"]).normalize()
            d = str(day.date())
            grid = pd.date_range(day, periods=24, freq="h")
            expected = [key(o) for o in original]
            actual = [key(o) for o in selected]
            groups = {}
            for i, (stamp, side, price, mw) in enumerate(expected):
                if mw != 6:
                    raise ValueError("Unexpected native row volume")
                groups.setdefault((stamp, side), []).append(i)
            changed = []
            fallback = []
            if audit["forecast"]:
                r = json.loads((V5 / f"{d}.json").read_text())
                p = V5 / f"orders-no-trail-{d}.parquet"
                ev = audit["forecast"]
                if not (
                    r["round_id"] == rid
                    and r["game_id"] == ack["game_id"]
                    and digest(p)
                    == r["no_trail_sha256"]
                    == ev["untrailed_orders_sha256"]
                    and digest(V5 / f"forecast-{d}.parquet")
                    == r["forecast_sha256"]
                    == ev["forecast_sha256"]
                    and pd.Timestamp(r["server_after_book"])
                    <= pd.Timestamp(audit["captured"])
                    < pd.Timestamp(ack["accepted_at"])
                    < pd.Timestamp(r["deadline"])
                ):
                    raise ValueError(
                        "Forecast identity, digest or predeadline order differs"
                    )
                q = pd.read_parquet(p)
                for t in grid:
                    adjusted = {}
                    for side in ["buy", "sell"]:
                        ix = sorted(
                            groups[t, side],
                            key=lambda i: expected[i][2],
                            reverse=side == "buy",
                        )
                        if len(ix) != 10:
                            raise ValueError("Incomplete native grid")
                        pure = sorted(q.xs(t, level=0)[side], reverse=side == "buy")
                        adjusted[side] = {
                            i: (pure[j] if j in (2, 7) else expected[i][2])
                            for j, i in enumerate(ix)
                        }
                    if max(adjusted["buy"].values()) >= min(adjusted["sell"].values()):
                        fallback.append(t.hour)
                        continue
                    for side, v in adjusted.items():
                        for i, x in v.items():
                            if expected[i][2] != x:
                                changed.append(i)
                                expected[i] = (t, side, x, 6.0)
            if (
                expected != actual
                or bool(changed) != audit["used"]
                or sorted(changed)
                != sorted(x["original_index"] for x in audit["changes"])
                or sorted(fallback) != sorted(audit["fallback_hours"])
            ):
                raise ValueError(
                    "Independent rank substitution/reference disagrees with transmitted orders"
                )
            print(
                d,
                rid,
                "accepted",
                ack["accepted_at"],
                "used",
                audit["used"],
                "changed rows",
                len(changed),
                "crossed hours",
                len(fallback),
                flush=True,
            )
            result = conn.execute(
                "select complete,data from results where round_id=?", (rid,)
            ).fetchone()
            curve = DATA / f"curves-{d}-{(day+pd.Timedelta(days=1)).date()}.parquet"
            if not result or not result[0] or not curve.exists():
                print("awaiting complete outcome or curve", flush=True)
                continue
            result = json.loads(result[1])
            if (
                result.get("voided_by")
                or result["revision"] != ack["revision"]
                or Counter(actual) != Counter(key(o) for o in result["orders"])
            ):
                raise ValueError("Official result differs from accepted book")
            official = pd.DataFrame(result["orders"])
            official.index = pd.to_datetime(official.delivery_utc, utc=True)
            curves = pd.read_parquet(curve).groupby("delivery_utc")
            for t in grid:
                obs = official.loc[t]
                rest = strip(curves.get_group(t), obs)
                realized = obs.realised_price_eur_mwh.iloc[0]
                report = dict(
                    t=t, round_id=rid, realized=realized, official=obs.pnl_eur.sum()
                )
                for label, book in [("selected", selected), ("native", original)]:
                    b = pd.DataFrame([book[i] for i in groups[t, "buy"]])
                    s = pd.DataFrame([book[i] for i in groups[t, "sell"]])
                    price, buy, sell = clear_many(
                        *rest,
                        b.price_eur_mwh.to_numpy(),
                        b.volume_mw.to_numpy(),
                        s.price_eur_mwh.to_numpy(),
                        s.volume_mw.to_numpy(),
                    )
                    report.update(
                        {
                            label: (buy - sell) * (realized - price),
                            label + "_buy": buy,
                            label + "_sell": sell,
                            label + "_price": price,
                        }
                    )
                if abs(report["selected"] - report["official"]) > 0.25:
                    raise ValueError("Selected cash does not reproduce actual")
                hours.append(report)
    if hours:
        frame = pd.DataFrame(hours)
        frame["delta"] = frame.selected - frame.native
        frame["changed_mwh"] = abs(
            (frame.selected_buy - frame.selected_sell)
            - (frame.native_buy - frame.native_sell)
        )
        frame.to_csv(DATA / "v5/mixed-two" / f"official-{trial_id}.csv", index=False)
        print(
            frame.groupby("round_id")[
                [
                    "official",
                    "selected",
                    "native",
                    "delta",
                    "changed_mwh",
                    "selected_buy",
                    "selected_sell",
                    "native_buy",
                    "native_sell",
                ]
            ]
            .sum()
            .round(3)
            .to_string(),
            flush=True,
        )
        print(
            "changed net fills",
            frame[frame.changed_mwh > 0.00001][
                ["t", "selected", "native", "delta", "changed_mwh"]
            ]
            .round(3)
            .to_string(index=False),
            flush=True,
        )
    return hours


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial_id")
    verify(parser.parse_args().trial_id)
