"""Explain departures from pinned V3 by exposure changes and clearing-price effects on released curves."""

import argparse
import numpy as np
import pandas as pd
from frozen import DATA
from switch import choose


def pair(scores, alternative):
    """Separate shared-clearing spread payoffs from each book's change in clearing price."""
    cols = [
        "pnl",
        "net_mwh",
        "entry",
        "limit_buy",
        "limit_sell",
        "sp",
        "da",
        "settlement",
        "da2",
        "da_static",
        "s1",
    ]
    a = scores[scores.name == alternative].set_index("t")[cols].sort_index()
    b = scores[scores.name == "v3"].set_index("t")[cols].reindex(a.index)
    old = b.net_mwh.to_numpy()
    new = a.net_mwh.to_numpy()
    shared = np.where(old * new > 0, np.sign(old) * np.minimum(abs(old), abs(new)), 0)
    add = (new - shared) * a.sp
    remove = -(old - shared) * a.sp
    impact = new * (a.da - a.entry) - old * (a.da - b.entry)
    z = pd.DataFrame(
        dict(
            v3=b.pnl,
            challenger=a.pnl,
            gain=a.pnl - b.pnl,
            added_profit=add.clip(lower=0),
            added_loss=add.clip(upper=0),
            avoided_loss=remove.clip(lower=0),
            forgone_profit=remove.clip(upper=0),
            entry_effect=impact,
            old=old,
            new=new,
            clearing=a.da,
            settlement=a.settlement,
            spread=a.sp,
            old_bid=b.limit_buy,
            old_ask=b.limit_sell,
            new_bid=a.limit_buy,
            new_ask=a.limit_sell,
            da_pred=a.da2,
            da_static=a.da_static,
        ),
        index=a.index,
    )
    if not np.allclose(z.gain, add + remove + impact, atol=0.001):
        raise ValueError("Paired exposure decomposition did not reconcile")
    return z


def daily(z):
    fields = [
        "v3",
        "challenger",
        "gain",
        "added_profit",
        "added_loss",
        "avoided_loss",
        "forgone_profit",
        "entry_effect",
    ]
    daily = z[fields].groupby(z.index.normalize()).sum()
    for d, g in z.groupby(z.index.normalize()):
        kind, adjust = choose(g.rename(columns={"da_pred": "da"}))
        daily.loc[d, "switch_selected"] = kind
        daily.loc[d, "adjustment"] = adjust
        daily.loc[d, "choose_gain"] = daily.at[d, "gain"] if kind == "thermal" else 0
        daily.loc[d, "v3_buy_mwh"] = g.old.clip(lower=0).sum()
        daily.loc[d, "v3_sell_mwh"] = -g.old.clip(upper=0).sum()
        daily.loc[d, "new_buy_mwh"] = g.new.clip(lower=0).sum()
        daily.loc[d, "new_sell_mwh"] = -g.new.clip(upper=0).sum()
        daily.loc[d, "da_mean"] = g.clearing.mean()
        daily.loc[d, "settle_mean"] = g.settlement.mean()
        daily.loc[d, "old_mid_mean"] = (g.old_bid + g.old_ask).mean() / 2
        daily.loc[d, "new_da_mean"] = g.da_pred.mean()
    return daily


def run(kind, end, examples):
    scores = pd.read_parquet(DATA / f"scores-{kind}.parquet")
    scores = scores[scores.method == "curves"]
    if end:
        scores = scores[scores.t < pd.Timestamp(end, tz="UTC") + pd.Timedelta(days=1)]
    for key in ["thermal", "physical"]:
        z = pair(scores, key)
        by = daily(z)
        print(kind, key, len(by), "days", "best and worst versus V3")
        out = pd.concat(
            [by.nlargest(3, "gain"), by.nsmallest(2, "gain"), by.nsmallest(2, "v3")]
        ).loc[lambda a: ~a.index.duplicated()]
        print(
            out[
                [
                    "v3",
                    "challenger",
                    "gain",
                    "added_profit",
                    "added_loss",
                    "avoided_loss",
                    "forgone_profit",
                    "entry_effect",
                    "v3_buy_mwh",
                    "v3_sell_mwh",
                    "new_buy_mwh",
                    "new_sell_mwh",
                    "da_mean",
                    "settle_mean",
                    "old_mid_mean",
                    "new_da_mean",
                ]
            ]
            .round(1)
            .to_string()
        )
        if key == "thermal":
            switched = by.choose_gain + by.v3
            print(
                "rule vs V3",
                round(switched.sum(), 2),
                round(by.v3.sum(), 2),
                round(by.choose_gain.sum(), 2),
                "vs always thermal",
                round((switched - by.challenger).sum(), 2),
                "switches",
                int((by.switch_selected == "thermal").sum()),
                "median advantage",
                round(by.choose_gain.median(), 2),
                "minus best",
                round(by.choose_gain.sum() - by.choose_gain.max(), 2),
            )
        for example in examples:
            if pd.Timestamp(example, tz="UTC") not in by.index:
                continue
            print(
                example,
                key,
                "gate rule",
                by.loc[example, ["switch_selected", "adjustment"]].to_dict(),
            )
            ex = (
                z.loc[example]
                .assign(magnitude=lambda a: a.gain.abs())
                .nlargest(2, "magnitude")
            )
            print(
                ex[
                    [
                        "old",
                        "new",
                        "clearing",
                        "settlement",
                        "spread",
                        "old_bid",
                        "old_ask",
                        "new_bid",
                        "new_ask",
                        "gain",
                    ]
                ]
                .round(2)
                .to_string()
            )
        by.to_parquet(DATA / f"attribution-{kind}-{key}.parquet")


def fundamentals(stamps):
    """Print gate-expected and subsequently realised physical contributions at requested UTC products."""
    from candidate import DAY, HOUR, gates, v
    from frozen import load_model
    from physical import error, phys_forecast
    from threadpoolctl import threadpool_limits

    h, _ = gates()
    model = load_model("physical.pkl")
    for stamp in stamps:
        t = pd.Timestamp(stamp, tz="UTC")
        d = t.normalize()
        ev = h.reindex(pd.date_range(d, periods=24, freq="h"))
        ctx = h[(h.index >= d - 45 * DAY) & (h.index < d)].copy()
        ctx.loc[
            ctx.index >= d - 12 * HOUR,
            [v.SETTLE, "demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"],
        ] = np.nan
        with threadpool_limits(limits=1):
            pred = phys_forecast(ev, ctx, model)[2].loc[t]
        actual = error(ev).loc[t]
        print(
            "Physical errors at",
            t,
            "MW actual minus expected",
            actual.round().to_dict(),
            "gate-expected spread contributions",
            (pred * model[0].coef_).round(2).to_dict(),
            "realised-implied spread contributions",
            (actual * model[0].coef_).round(2).to_dict(),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cohort", choices=["history", "forward"])
    p.add_argument("--end")
    p.add_argument("--dates", nargs="*", default=[])
    p.add_argument("--fundamentals", nargs="*", default=[])
    a = p.parse_args()
    run(a.cohort, a.end, a.dates)
    if a.fundamentals:
        fundamentals(a.fundamentals)
