"""Switch whole orders to untrailed V5 on prices that would cross in the registered two-rung mixture."""

import sys
import pandas as pd

from evening_grade import TEAMS, marks
import mixed_two

OUT = mixed_two.OUT
PAPER = OUT.parent / "cross-confirmed"


def evaluate(hours):
    """Pair full V5 on crossed hours and its exact complement with native on fixed official public intervals."""
    h = hours.copy()
    for key, mask in (("cross", h.fallback), ("complement", ~h.fallback.astype(bool))):
        h[key] = h.native.where(~mask, h.pure)
        h[key + "_mw"] = h.pure_mw.where(mask, 0.0)
        h[key + "_delta"] = h[key] - h.native
    public = marks()
    records = []
    for j in range(1, len(public)):
        t0, t1 = public.index[j - 1 : j + 1]
        grid = pd.date_range(t0, t1, freq="h", inclusive="left")
        if not grid.isin(h.index).all():
            continue
        p = public.iloc[j] - public.iloc[j - 1]
        s = h.loc[grid].sum()
        if abs(p[TEAMS[0]] - s.actual) > 3:
            raise ValueError("Official cash does not reconcile")
        records.append(
            dict(
                start=t0,
                end=t1,
                hours=len(grid),
                **s.to_dict(),
                **p[TEAMS[1:]].to_dict(),
            )
        )
    return h, pd.DataFrame(records)


def summary(g, group):
    """Return cash, changed-MWh stress, concentration, drawdown and named rival gaps."""
    rows = []
    for k in ["cross", "complement"]:
        d = g[k] - g.native
        a = g[k].sum()
        cum = pd.concat([pd.Series([0.0]), g[k].cumsum()], ignore_index=True)
        r = dict(
            group=group,
            policy=k,
            periods=len(g),
            native=g.native.sum(),
            pure=g.pure.sum(),
            cash=a,
            gain=d.sum(),
            mw=g[k + "_mw"].sum(),
            exbest=d.sum() - d.max(),
            median=d.median(),
            worst_gain=d.min(),
            worst_cash=g[k].min(),
            wins=(d > 0.005).sum(),
            drawdown=(cum.cummax() - cum).max(),
        )
        r["stress5"] = r["gain"] - 5 * r["mw"]
        r["stress15"] = r["gain"] - 15 * r["mw"]
        for team in TEAMS[1:]:
            if team in g:
                r[team] = g[team].sum()
                r[team + "_gap"] = a - g[team].sum()
        rows.append(r)
    return rows


def run(mode):
    """Use disjoint noon cutoffs for discovery, earlier testing and later testing; record full UTC days separately."""
    folder = OUT if mode == "historical" else PAPER
    z = pd.read_parquet(folder / f"{mode}-hours.parquet")
    h, w = evaluate(z)
    if w.empty:
        return
    w.to_csv(folder / f"cross-{mode}-windows.csv", index=False)
    directions = []
    reports = []
    boundaries = (
        [
            ("earlier", "2025-07-30", "2025-09-30"),
            ("discovery", "2025-09-30", "2025-12-13"),
            ("later", "2025-12-13", "2025-12-24"),
            ("post_review", "2025-12-24", "2025-12-30"),
        ]
        if mode == "historical"
        else [("preregistered", "2025-12-01", "2026-07-01")]
    )
    for label, lo, hi in boundaries:
        left, right = (pd.Timestamp(x + " 12:00Z") for x in [lo, hi])
        cuts = w[(w.start >= left) & (w.end <= right)]
        if not cuts.empty:
            reports += summary(cuts, label + "_public")
        hours = h[(h.index >= left) & (h.index < right)]
        for side in ["cross_up", "cross_down"]:
            part = hours[hours[side]]
            directions.append(
                dict(
                    group=label,
                    side=side,
                    hours=len(part),
                    delta=part.pure_delta.sum(),
                    changed_mwh=part.pure_mw.sum(),
                    delta_net_mwh=(part.pure_net - part.native_net).sum(),
                )
            )
        days = hours.groupby(hours.index.normalize()).sum()
        cnt = hours.groupby(hours.index.normalize()).size()
        days = days[cnt == 24]
        if not days.empty:
            reports += summary(days, label + "_days")
    pd.DataFrame(directions).to_csv(
        folder / f"cross-{mode}-directions.csv", index=False
    )
    s = pd.DataFrame(reports)
    s.to_csv(folder / f"cross-{mode}-summary.csv", index=False)
    print(s[s.group.str.endswith("public")].round().to_string(index=False), flush=True)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "watch":
        mixed_two.OUT = PAPER
        mixed_two.watch()
    elif mode == "forward":
        mixed_two.OUT = PAPER
        mixed_two.grade("2025-12-31", "2026-01-11", fresh=True)
        if (PAPER / "forward-hours.parquet").exists():
            run(mode)
    else:
        run(mode)
