"""Test |V3 spread| thresholds against native fills and re-cleared marketable 6 MW tranches."""

import argparse
import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from v5_score import clear_many, strip


def score(ledger, folders, forecast):
    """Move the outermost same-direction 6 MW rung to the price bound when absolute S exceeds 12."""
    rows = []
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for (raw,) in db.execute(
            "SELECT data FROM results WHERE complete=1 AND round_id NOT IN "
            "(SELECT round_id FROM trial_rounds)"
        ):
            res = json.loads(raw)
            if not res or res.get("voided_by") or len(res["orders"]) != 480:
                continue
            orders = pd.DataFrame(res["orders"])
            orders["hour"] = pd.to_datetime(orders.delivery_utc, utc=True)
            day = orders.hour.min().date()
            if orders.hour.min() not in forecast.index or not orders.volume_mw.eq(6).all():
                continue
            key = f"curves-{day}-{day+pd.Timedelta(days=1)}.parquet"
            path = next((f/key for f in folders if (f/key).exists()), None)
            if path is None:
                raise ValueError(f"Missing curve on {day}")
            curves = pd.read_parquet(path).groupby("delivery_utc")
            for hour, a in orders.groupby("hour"):
                s_hat = forecast.at[hour, "sp_stale"]
                direction = np.sign(s_hat)
                buy, sell = a[a.side.eq("buy")], a[a.side.eq("sell")]
                net = buy.filled_mw.sum() - sell.filled_mw.sum()
                da = a.day_ahead_price_eur_mwh.iloc[0]
                settle = a.realised_price_eur_mwh.iloc[0]
                gain = feedback = changed = np.nan
                if abs(s_hat) > 12:
                    grid = strip(curves.get_group(hour),a)
                    bids = buy.price_eur_mwh.to_numpy(copy=True)
                    asks = sell.price_eur_mwh.to_numpy(copy=True)
                    if direction > 0:
                        bids[bids.argmin()] = 1200.0
                    else:
                        asks[asks.argmax()] = -500.0
                    p,b,s = clear_many(*grid,bids,buy.volume_mw.to_numpy(),asks,sell.volume_mw.to_numpy())
                    new_net = b-s
                    changed = direction*(new_net-net)
                    gain = new_net*(settle-p)-a.pnl_eur.sum()
                    feedback = -0.0187*new_net*(new_net-net)
                rows.append((hour,s_hat,settle-da,direction*net,gain,feedback,changed))
    return pd.DataFrame(rows,columns=["hour","s_hat","spread","aligned_native_net",
                                       "gain","feedback","changed"]).set_index("hour").sort_index()


def stats(sample,threshold):
    """Count free-fill accuracy and measure the realizable uplift from the displaced outer rung."""
    q=sample[sample.s_hat.abs()>threshold]
    if q.empty:
        return {}
    signed=np.sign(q.s_hat)*q.spread
    result=dict(eligible=len(sample),calls=len(q),frequency=len(q)/len(sample),hit=(signed>0).mean(),
                mean_directional_eur_mwh=signed.mean(), mean_abs_prediction=q.s_hat.abs().mean())
    if "changed" not in q:
        return result
    changed=q.changed.abs()>0.002
    net=q.aligned_native_net
    lift=q.gain + q.feedback
    daily=lift.groupby(q.index.date).sum()
    result.update(aligned_net_mw=net.mean(),aligned_hours=(net>0.002).sum(),
                  full_hours=(net>=59.998).sum(),flat_hours=(net.abs()<=0.002).sum(),
                  contrary_hours=(net< -0.002).sum(),flat_ev=signed[net.abs()<=0.002].mean(),
                  incremental_fill_hours=changed.sum(),incremental_mwh=q.changed.sum(),
                  realized_gain=q.gain.sum(),feedback_gain=lift.sum(),
                  feedback_stress=lift.sum()-5*q.changed.abs().sum(),
                  actual_eur_per_changed_mwh=q.gain.sum()/q.changed.sum() if q.changed.sum()>0 else np.nan,
                  hit_on_changed=(signed[changed]>0).mean(),feedback_ex2=lift.sum()-daily.nlargest(2).sum())
    return result


def report(frame,source):
    """Produce threshold/side diagnostics for the original cohort, later periods and individual months."""
    periods={"all":frame}
    if source=="live":
        periods.update(original=frame.loc[:"2026-01-15"], jan16_22=frame.loc["2026-01-16":"2026-01-22"],
                       extension=frame.loc["2026-01-23":], march_april=frame.loc["2026-03-01":])
    periods.update(dict(tuple(frame.groupby(frame.index.strftime("%Y-%m")))))
    rows=[]
    for period,part in periods.items():
        for side,mask in (("all",part.s_hat.notna()),("long",part.s_hat>0),("short",part.s_hat<0)):
            for t in (12,15):
                r=stats(part[mask],t)
                if r:
                    rows.append(dict(source=source,period=period,side=side,threshold=t,**r))
    return pd.DataFrame(rows)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("ledger","original","later","archive","output"):
        p.add_argument(k,type=Path)
    p.add_argument("curves",type=Path,nargs="+")
    a=p.parse_args()
    f=pd.concat([pd.read_parquet(a.original)[["sp_stale"]],pd.read_parquet(a.later)[["sp_stale"]]])
    live=score(a.ledger,a.curves,f)
    archive=pd.read_parquet(a.archive).rename(columns={"sp_stale":"s_hat"}).dropna(subset=["spread","s_hat"])
    pd.concat([report(live,"live"),report(archive,"archive")]).to_csv(a.output,index=False,float_format="%.7f")
