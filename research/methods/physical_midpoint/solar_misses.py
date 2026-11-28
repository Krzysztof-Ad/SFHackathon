"""Compare pre-gate solar disagreement and revisions with later midday solar forecast misses."""
from pathlib import Path
import json
import sqlite3
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
HISTORY=Path.home()/".cache/sfhackathon/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f"
LEDGER=Path.home()/".local/state/sfhackathon/live/ledger.sqlite3"
PROVIDERS=[f"solar_forecaster_{i}" for i in range(1,5)]
REV=["rev_solar_1_9","rev_solar_1_17"]
DATES=("2025-04-24","2025-05-23","2025-06-13")

def panel():
    h=pd.read_parquet(HISTORY/"prices_hourly",columns=["delivery_utc",*PROVIDERS,"solar_installed_mw","solar_mw"]).set_index("delivery_utc")
    h=h.join(pd.read_parquet(HISTORY/"revisions_hourly_v3.parquet",columns=REV))
    with sqlite3.connect(LEDGER.as_uri()+"?mode=ro",uri=True) as db:
        rows=db.execute("""select m.delivery_utc,m.outlook_json,r.rev_json,m.solar_mw from live_market m
            left join live_revisions r using(delivery_utc) where m.delivery_day between '2025-01-01' and '2025-06-13'
            and m.realised_available=1 and m.voided_by is null""").fetchall()
    live=pd.DataFrame([dict(**{k:v for k,v in json.loads(o).items() if k in PROVIDERS+["solar_installed_mw"]},**{k:v for k,v in json.loads(rv or "{}").items() if k in REV},solar_mw=a) for t,o,rv,a in rows],index=pd.to_datetime([t for t,*_ in rows],utc=True))
    f=pd.concat([h,live]).sort_index()
    weights=pd.Series(dict(zip(PROVIDERS,[.368,.070,.374,.188])))
    f["auction_solar"]=f[PROVIDERS].mul(weights).sum(axis=1)/f[PROVIDERS].notna().mul(weights).sum(axis=1)
    f["error"]=f.solar_mw-f.auction_solar
    f["disagreement"]=f[PROVIDERS].std(axis=1)
    f["range"]=f[PROVIDERS].max(axis=1)-f[PROVIDERS].min(axis=1)
    for v in ["error","disagreement","range",*REV]:
        f[v+"_capacity"]=f[v]/f.solar_installed_mw
    midday=f[(f.index.hour>=9)&(f.index.hour<=14)]
    daily=midday.groupby(midday.index.normalize()).mean()
    daily=daily[midday.groupby(midday.index.normalize()).error.count().eq(6)]
    return f,daily

def report():
    saved=HERE/"solar-daily.parquet"
    if saved.exists():daily=pd.read_parquet(saved)
    else:
        _,daily=panel();daily.to_parquet(saved)
    ref=daily.loc["2023":"2024"]
    rows=[];tail=[]
    for key in DATES:
        d=pd.Timestamp(key,tz="UTC");event=daily.loc[d]
        dist=abs(ref.index.dayofyear-d.dayofyear)
        season=ref[np.minimum(dist,366-dist)<=30]
        row=dict(day=key,archive_days=len(ref),season_days=len(season),forecast_mw=event.auction_solar,
            actual_mw=event.solar_mw,error_mw=event.error,disagreement_mw=event.disagreement,rev9_mw=event[REV[0]],rev17_mw=event[REV[1]])
        for name,peer in (("full",ref),("season",season)):
            for metric in ["error","disagreement",*REV]:
                obs=event[metric+"_capacity"]
                values=peer[metric+"_capacity"].dropna()
                row[name+"_"+metric+"_abs_pct"]=100*(values.abs()<=abs(obs)).mean()
                row[name+"_"+metric+"_signed_pct"]=100*(values<=obs).mean()
            for metric in ["disagreement",*REV]:
                gx=peer[metric+"_capacity"]
                threshold=gx.abs().quantile(.9)
                active=gx.abs()>=threshold
                if metric in REV:active=active & np.sign(gx).eq(np.sign(event[metric+"_capacity"]))
                y=peer.loc[active,"error_capacity"].dropna()
                th=peer.error_capacity.abs().quantile(.9)
                tail.append(dict(day=key,reference=name,metric=metric,extreme_now=abs(event[metric+"_capacity"])>=threshold,
                    historical_flagged=len(y),mean_signed_error_mw=peer.loc[y.index,"error"].mean(),p_same_direction=(np.sign(y)==np.sign(event.error)).mean(),p_top_decile_error=(y.abs()>=th).mean()))
        rows.append(row)
    out=pd.DataFrame(rows);out.to_csv(HERE/"solar-events.csv",index=False)
    pd.DataFrame(tail).to_csv(HERE/"solar-tail-frequency.csv",index=False)
    # Single archive-defined alarms, then grade all eligible live days after training.
    qa=[]
    h=daily.loc["2025-02-08":"2025-06-13"]
    for variable in ["disagreement",*REV]:
        input90=ref[variable+"_capacity"].abs().quantile(.9)
        error90=ref.error_capacity.abs().quantile(.9)
        valid=h[[variable+"_capacity","error_capacity"]].dropna()
        alert=valid[variable+"_capacity"].abs()>=input90
        miss=valid.error_capacity.abs()>=error90
        qa.append(dict(metric=variable,days=len(valid),alerts=alert.sum(),large_misses=miss.sum(),true_positives=(alert&miss).sum(),false_positives=(alert&~miss).sum(),
            recall=(alert&miss).sum()/miss.sum(),precision=(alert&miss).sum()/alert.sum(),base_rate=miss.mean(),
            signed_corr=valid[variable+"_capacity"].corr(valid.error_capacity),absolute_corr=valid[variable+"_capacity"].abs().corr(valid.error_capacity.abs())))
    pd.DataFrame(qa).to_csv(HERE/"solar-alarms.csv",index=False)
    print(out[["day","forecast_mw","actual_mw","error_mw","disagreement_mw","rev9_mw","rev17_mw","season_error_abs_pct","season_disagreement_abs_pct","season_rev_solar_1_9_abs_pct","season_rev_solar_1_17_abs_pct"]].round(1).to_string(index=False))
    print(pd.DataFrame(qa).round(3).to_string(index=False))

if __name__=="__main__":report()
