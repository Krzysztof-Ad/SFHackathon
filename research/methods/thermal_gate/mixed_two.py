"""Paper two six-MW V5 prices in each otherwise native side and reject self-crossing hours."""

import json
import sys
import time
import numpy as np
import pandas as pd

from candidate import db
from connection import connect
from evening_deferral import levels
from outer_rung import V5
from frozen import DATA
from v5 import digest
from v5_score import strip, clear_many

OUT = V5.parent / "mixed-two"


def mixture(day, r):
    """Read and verify two predeadline source ladders; retain the signed V5 volumes only for its pure comparator."""
    obj = levels(day, r)
    if obj is None:
        return
    q, native_source = obj
    fp = V5 / f"orders-no-trail-{day}.parquet"
    if digest(fp) != r["no_trail_sha256"] or pd.Timestamp(
        r["server_after_book"]
    ) >= pd.Timestamp(r["deadline"]):
        raise ValueError("Original V5 book failed hash or deadline")
    v = pd.read_parquet(fp)
    if not q.index.equals(v.index) or len(v) != 240 or not np.all(q.mw == 6):
        raise ValueError("Unexpected native or V5 grid")
    o = q[["buy", "sell", "mw"]].copy()
    for side in ["buy", "sell"]:
        # Actual native and signed pure grids arrive in within-side aggression order.
        a = q[side].to_numpy().reshape(24, 10)
        b = v[side].to_numpy().reshape(24, 10)
        direction = 1 if side == "sell" else -1
        if (direction * np.diff(a, axis=1) < 0).any() or (
            direction * np.diff(b, axis=1) < 0
        ).any():
            raise ValueError("Unexpected source ladder order")
        m = a.copy()
        m[:, [2, 7]] = b[:, [2, 7]]
        o["pure_" + side] = b.ravel()
        o["mixed_" + side] = m.ravel()
    o["pure_mw"] = v.mw
    crossed = o.mixed_buy.groupby(level=0).max() >= o.mixed_sell.groupby(level=0).min()
    o["fallback"] = np.repeat(crossed.to_numpy(), 10)
    for s in ["buy", "sell"]:
        o["mixed_" + s] = o["mixed_" + s].mask(o.fallback, o[s])
    return o, native_source


def watch():
    """Certify each frozen book on the read-only status stream and retain every elapsed gap."""
    reg = json.loads((OUT / "registration.json").read_text())
    with connect(timeout=3, max_retries=0) as client:
        while True:
            try:
                fp = sorted(V5.glob("20??-??-??.json"))[-1]
                r = json.loads(fp.read_text())
                day = r["delivery_day"]
                for dt in pd.date_range(
                    reg["start"],
                    min(
                        pd.Timestamp(reg["end"]),
                        pd.Timestamp(day) - pd.Timedelta(days=1),
                    ),
                ):
                    gap = OUT / f"{dt.date()}.json"
                    if not gap.exists():
                        gap.write_text(
                            json.dumps(dict(day=str(dt.date()), status="gap"))
                        )
                if day > reg["end"]:
                    return
                proof = OUT / f"{day}.json"
                if (
                    reg["start"] <= day
                    and not proof.exists()
                    and pd.Timestamp.now(tz="UTC")
                    < pd.Timestamp(r["deadline"]) - pd.Timedelta(seconds=0.5)
                ):
                    obj = mixture(day, r)
                    if obj:
                        q, src = obj
                        p = OUT / f"levels-{day}.parquet"
                        q.to_parquet(p)
                        s = client.get_game_status()
                        t = pd.Timestamp(s["server_time"])
                        if (
                            str(s["game"]["id"]) == r["game_id"]
                            and str(s["current_round"]["id"]) == r["round_id"]
                            and s["current_round"]["state"] == "open"
                            and t < pd.Timestamp(r["deadline"])
                        ):
                            with proof.open("x") as f:
                                json.dump(
                                    dict(
                                        day=day,
                                        status="captured",
                                        round_id=r["round_id"],
                                        game_id=r["game_id"],
                                        gate=r["gate"],
                                        deadline=r["deadline"],
                                        server_after_book=str(t),
                                        levels_sha256=digest(p),
                                        v5_sha256=r["no_trail_sha256"],
                                        native_sha256=src,
                                    ),
                                    f,
                                )
                            print(day, t, flush=True)
            except Exception as e:
                print(type(e).__name__, str(e), flush=True)
            time.sleep(0.35)


def grade(start, end, fresh=False):
    """Replay each complete source pair on stripped official curves and match public returns only on complete noon windows."""
    from evening_grade import marks, TEAMS

    public = marks()
    records = []
    skipped = []
    for dt in pd.date_range(start, end):
        day = str(dt.date())
        receipt = V5 / f"{day}.json"
        curve = DATA / f"curves-{day}-{(dt+pd.Timedelta(days=1)).date()}.parquet"
        if not receipt.exists() or not curve.exists():
            skipped.append((day, "source or curve"))
            continue
        r = json.loads(receipt.read_text())
        if fresh:
            pp = OUT / f"{day}.json"
            if not pp.exists() or json.loads(pp.read_text())["status"] != "captured":
                skipped.append((day, "missing fresh capture"))
                continue
            proof = json.loads(pp.read_text())
            lp = OUT / f"levels-{day}.parquet"
            if (
                digest(lp) != proof["levels_sha256"]
                or proof["round_id"] != r["round_id"]
                or pd.Timestamp(proof["server_after_book"])
                >= pd.Timestamp(proof["deadline"])
            ):
                raise ValueError("Invalid mixed confirmation")
            q = pd.read_parquet(lp)
        else:
            o = mixture(day, r)
            if not o:
                skipped.append((day, "native missing"))
                continue
            q, _ = o
        with db() as c:
            row = c.execute(
                "select data from results where complete=1 and round_id=?",
                (r["round_id"],),
            ).fetchone()
        if not row:
            skipped.append((day, "settlement missing"))
            continue
        result = json.loads(row[0])
        if result.get("voided_by"):
            skipped.append((day, "void"))
            continue
        raw = pd.DataFrame(result["orders"])
        raw.index = pd.to_datetime(raw.delivery_utc, utc=True)
        curves = pd.read_parquet(curve).groupby("delivery_utc")
        for t, g in q.groupby(level=0):
            actual = raw.loc[t]
            grid = strip(curves.get_group(t), actual)
            settle = actual.realised_price_eur_mwh.iloc[0]
            record = dict(
                t=t,
                actual=actual.pnl_eur.sum(),
                fallback=bool(g.fallback.iloc[0]),
                cross_up=bool(g.pure_buy.iloc[2] >= g.sell.iloc[0]),
                cross_down=bool(g.pure_sell.iloc[2] <= g.buy.iloc[0]),
            )
            if int(record["cross_up"]) + int(record["cross_down"]) != int(
                record["fallback"]
            ):
                raise ValueError("Crossing attribution does not match gate decision")
            for k, pre, sz in [
                ("native", "", "mw"),
                ("pure", "pure_", "pure_mw"),
                ("mixed", "mixed_", "mw"),
            ]:
                p, b, s = clear_many(
                    *grid,
                    g[pre + "buy"].to_numpy(),
                    g[sz].to_numpy(),
                    g[pre + "sell"].to_numpy(),
                    g[sz].to_numpy(),
                )
                record[k] = (b - s) * (settle - p)
                record[k + "_net"] = b - s
            records.append(record)
    if not records:
        print("No complete days", skipped)
        return
    z = pd.DataFrame(records).set_index("t").sort_index()
    for k in ["mixed", "pure"]:
        z[k + "_delta"] = z[k] - z.native
        z[k + "_mw"] = (z[k + "_net"] - z.native_net).abs()
        z[k + "_stress5"] = z[k + "_delta"] - 5 * z[k + "_mw"]
    tag = "forward" if fresh else "historical"
    z.to_parquet(OUT / f"{tag}-hours.parquet")
    days = z.groupby(z.index.normalize()).sum()
    days.to_csv(OUT / f"{tag}-days.csv")
    wins = []
    for i in range(1, len(public)):
        t0, t1 = public.index[i - 1 : i + 1]
        grid = pd.date_range(t0, t1, freq="h", inclusive="left")
        if not grid.isin(z.index).all():
            continue
        s = z.loc[grid].sum()
        change = public.iloc[i] - public.iloc[i - 1]
        if abs(s.actual - change[TEAMS[0]]) > 3:
            raise ValueError("Public cut does not reconcile actual")
        wins.append(
            dict(start=t0, end=t1, **s.to_dict(), **change[TEAMS[1:]].to_dict())
        )
    w = pd.DataFrame(wins)
    w.to_csv(OUT / f"{tag}-windows.csv", index=False)
    print(
        "gaps",
        skipped,
        "days",
        len(days),
        "hours",
        len(z),
        "fallback",
        z.fallback.sum(),
        flush=True,
    )

    def report(k, h):
        if h.empty:
            return
        s = h.sum(numeric_only=True)
        s["n"] = len(h)
        s["wins"] = (h.mixed_delta > 0.005).sum()
        s["less_best"] = s.mixed_delta - h.mixed_delta.max()
        s["worst_delta"] = h.mixed_delta.min()
        s["worst_cash"] = h.mixed.min()
        print(
            k,
            s.filter(
                items=[
                    "n",
                    "native",
                    "pure",
                    "mixed",
                    "pure_delta",
                    "mixed_delta",
                    "mixed_mw",
                    "mixed_stress5",
                    "wins",
                    "less_best",
                    "worst_delta",
                    "worst_cash",
                    *TEAMS[1:],
                ]
            )
            .round(2)
            .to_dict(),
        )

    report("all days", days)
    for m, g in days.groupby(days.index.month):
        report("days " + str(m), g)
    if not w.empty:
        report("public", w)
        for m, g in w.groupby(w.end.dt.month):
            report("public ending month " + str(m), g)
        if not fresh:
            report(
                "public through Dec13", w[w.end <= pd.Timestamp("2025-12-13 12:00Z")]
            )


if __name__ == "__main__":
    if sys.argv[1] == "watch":
        watch()
    elif sys.argv[1] == "grade":
        grade(sys.argv[2], sys.argv[3], len(sys.argv) > 4 and sys.argv[4] == "fresh")
