"""Test a gate-only physical spread margin and a single renewable-weather confidence veto on V3 span tightening."""

import json
from pathlib import Path
import numpy as np
import pandas as pd

from candidate import db
from evening_deferral import levels
from frozen import DATA
from outer_rung import V5
from v5 import digest
from v5_score import clear_many, strip

OUT = DATA / "weather-span"
CACHE = (
    Path.home()
    / ".local/state/sfhackathon/research/auction-allocation-20261128/buffer-span/hourly.parquet"
)
CAL = "2025-09-30"
SPANS = (14.0, 22.0)


def inputs(day):
    """Return signed 24-hour predicted cash from the tighter ladder and a dimensionless weather uncertainty measure."""
    rr = V5 / f"{day}.json"
    if not rr.exists():
        return
    r = json.loads(rr.read_text())
    fp = V5 / f"forecast-{day}.parquet"
    gp = DATA / "gate-inputs" / f"hourly-{day}.parquet"
    if (
        digest(fp) != r["forecast_sha256"]
        or digest(gp) != r["feature_sha256"]
        or pd.Timestamp(r["server_after_book"]) >= pd.Timestamp(r["deadline"])
    ):
        raise ValueError("Source hash or chronology mismatch")
    obj = levels(day, r)
    if obj is None:
        return
    q, origin = obj
    f = pd.read_parquet(fp)
    h = pd.read_parquet(gp).loc[f.index]
    time = pd.date_range(day, periods=24, freq="h", tz="UTC")
    if not time.equals(f.index) or h.realised_price_eur_mwh.notna().any():
        raise ValueError("Incomplete grid or unreleased outcome present")
    b = q.buy.to_numpy().reshape(24, 10)
    s = q.sell.to_numpy().reshape(24, 10)
    center = (b[:, 0] + s[:, 0]) / 2
    physical = []
    for k in ["load", "wind", "solar"]:
        a = h[[f"{k}_forecaster_{i}" for i in range(1, 5)]].to_numpy()
        if not np.isfinite(a).all():
            raise ValueError("Missing provider")
        physical.append(a)
    load, wind, solar = physical
    den = load.mean()
    dispersion = (wind.std(axis=1) + solar.std(axis=1)).mean() / den
    residual = (load - wind - solar).mean(axis=1)
    ramp = np.abs(np.diff(residual)).max() / den
    form = dict(
        day=day,
        dispersion=dispersion,
        ramp=ramp,
        weather=dispersion + ramp,
        mean_da=f.da.mean(),
        mean_spread=f.physical_spread.mean(),
    )
    caps = r["order_constraints"]
    floor, ceiling = caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"]
    variants = {30.5: (b, s)}
    pdahat = f.da.to_numpy()[:, None]

    def net(bb, ss):
        return 6 * ((bb > pdahat).sum(axis=1) - (ss < pdahat).sum(axis=1))

    old = net(b, s)
    for span in SPANS:
        w = 4.5 + span * np.linspace(0, 1, 10) ** 1.35
        bb = np.array([[round(float(c - v), 4) for v in w] for c in center])
        ss = np.array([[round(float(c + v), 4) for v in w] for c in center])
        if (bb < floor).any() or (ss > ceiling).any():
            raise ValueError("Narrower prices extend past the validated native book")
        variants[span] = bb, ss
        form["margin" + str(int(span))] = np.dot(net(bb, ss) - old, f.physical_spread)
    return form, r, variants


def replay(day, r, books):
    """Price previously uncached dates on the same residual market and use realized price only inside grading."""
    dt = pd.Timestamp(day, tz="UTC")
    curve = DATA / f"curves-{day}-{(dt+pd.Timedelta(days=1)).date()}.parquet"
    with db() as c:
        record = c.execute(
            "select data from results where round_id=? and complete=1", (r["round_id"],)
        ).fetchone()
    if not curve.exists() or record is None:
        return []
    result = json.loads(record[0])
    if result.get("voided_by"):
        return []
    o = pd.DataFrame(result["orders"])
    o.index = pd.to_datetime(o.delivery_utc, utc=True)
    if len(o.index.unique()) != 24:
        return []
    curves = pd.read_parquet(curve).groupby("delivery_utc")
    v = np.repeat(6.0, 10)
    rows = []
    for i, t in enumerate(pd.date_range(dt, periods=24, freq="h")):
        act = o.loc[t]
        res = strip(curves.get_group(t), act)
        settle = act.realised_price_eur_mwh.iloc[0]
        actual_net = (
            act.loc[act.side == "buy", "filled_mw"].sum()
            - act.loc[act.side == "sell", "filled_mw"].sum()
        )
        for span, (bb, ss) in books.items():
            p, b, s = clear_many(*res, bb[i], v, ss[i], v)
            n = b - s
            cash = n * (settle - p)
            rows.append(
                dict(
                    day=day,
                    time=t,
                    buffer=4.5,
                    span=span,
                    cash=cash,
                    feedback=cash - 0.01843 * n * (n - actual_net),
                    mwh=b + s,
                    net=n,
                )
            )
    f = pd.DataFrame(rows)
    base = f[f.span == 30.5].set_index("time").net
    f["changed_mwh"] = (f.net - f.time.map(base)).abs()
    return f.to_dict("records")


def evaluate(start="2025-07-31", end="2026-02-10"):
    OUT.mkdir(exist_ok=True)
    old = pd.read_parquet(CACHE)
    old = old[(old.buffer == 4.5) & old.span.isin([*SPANS, 30.5])]
    last = str(max(old.day))[:10]
    bydate = set(old.day.astype(str).str[:10])
    extra = []
    features = []
    gaps = []
    for t in pd.date_range(start, end):
        day = str(t.date())
        if day <= last and day not in bydate:
            gaps.append((day, "original curve replay missing"))
            continue
        inp = inputs(day)
        if not inp:
            gaps.append((day, "missing presealed sources"))
            continue
        f, r, books = inp
        if day > last:
            rows = replay(day, r, books)
            if not rows:
                gaps.append((day, "unavailable settlement/curve"))
                continue
            extra.extend(rows)
        features.append(f)
    f = pd.DataFrame(features).set_index("day")
    print("gaps", gaps, flush=True)
    data = pd.concat([old, pd.DataFrame(extra)], ignore_index=True)
    data["day"] = data.day.astype(str).str[:10]
    daily = data.groupby(["day", "span"])[["cash", "feedback", "changed_mwh"]].sum()
    thr = f[f.index <= CAL].weather.quantile(0.75)
    decision_frames = []
    f.to_csv(OUT / "presealed-features.csv")
    out = []
    for span in SPANS:
        d = daily.xs(span, level="span").join(f, how="inner")
        baseline = daily.xs(30.5, level="span")
        d["base"] = baseline.cash
        d["adv"] = d.cash - d.base
        d["fedge"] = d.feedback - baseline.feedback
        econ = d["margin" + str(int(span))] > 0
        conf = d.weather <= thr
        decision_frames.append(
            d.assign(
                span=span, margin_decision=econ, weather_margin_decision=econ & conf
            )
        )
        for scope, subset in [
            ("cal", d.index <= CAL),
            ("octdec", (d.index > CAL) & (d.index < "2026-01-01")),
            ("jan", (d.index >= "2026-01-01") & (d.index < "2026-02-01")),
            ("feb", d.index >= "2026-02-01"),
            ("holdout", d.index > CAL),
        ]:
            for label, rule in [
                ("native", pd.Series(False, index=d.index)),
                ("tight", pd.Series(True, index=d.index)),
                ("margin", econ),
                ("weather_margin", econ & conf),
            ]:
                g = d[subset]
                pick = rule[subset]
                edge = g.adv * pick
                stress = (g.fedge - 5 * g.changed_mwh) * pick
                out.append(
                    dict(
                        span=span,
                        scope=scope,
                        policy=label,
                        days=len(g),
                        tight_days=pick.sum(),
                        cash=(g.base + edge).sum(),
                        gain=edge.sum(),
                        over_tight=(edge - g.adv).sum(),
                        over_tight_exbest=(edge - g.adv).sum() - (edge - g.adv).max(),
                        stress5=stress.sum(),
                        exbest2=edge.sum() - edge.nlargest(2).sum(),
                        worst=edge.min(),
                        wins=(edge > 0.005).sum(),
                    )
                )
    pd.concat(decision_frames).to_csv(OUT / "decisions.csv")
    summary = pd.DataFrame(out)
    summary.to_csv(OUT / "summary.csv", index=False)
    print("calibration threshold", thr)
    print(
        summary[summary.scope.isin(["jan", "feb", "holdout"])]
        .round(0)
        .to_string(index=False),
        flush=True,
    )


if __name__ == "__main__":
    evaluate()
