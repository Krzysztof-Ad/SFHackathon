"""Score the predeclared 18-hour V3 sale concentration rule against overlapping full-sized paper books."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import pandas as pd
from build_switch_panel import build
from capture import HERE

def prepare(folder, end):
    """Combine the archived book panels and saved gate-only DA estimates through the exclusive end date."""
    archived=pd.read_parquet(HERE/"switch-panel.parquet")[["v3_sell","v3","mid","v3_mwh"]]
    own=pd.read_parquet(HERE/"hourly.parquet").set_index("delivery_utc").rename(columns={"v3_cash":"v3","mid_cash":"mid","v3_net":"v3_mwh"})
    submitted=pd.concat([pd.read_parquet(f)["v3_sell"] for f in sorted((HERE/"receipts").glob("book-*.parquet"))])
    tail=build(folder,start="2025-06-21",end=end,save=False)
    panel=pd.concat([archived,own[["v3","mid","v3_mwh"]].join(submitted),tail[["v3_sell","v3","mid","v3_mwh"]]]).sort_index()
    prices=[];sources=[]
    for file in [folder/"reconstructed.parquet",*sorted(folder.glob("forward-*.parquet"))]:
        if file.name.startswith("forward-") and file.name[8:18]>=end:continue
        fingerprint=sha256(file.read_bytes()).hexdigest()
        if file.name.startswith("forward-"):
            proof=json.loads(file.with_suffix(".json").read_text())
            if proof["price_sha256"]!=fingerprint or pd.Timestamp(proof["server_after_book"])>=pd.Timestamp(proof["deadline"]):
                raise ValueError(f"Invalid source timing/hash {file.name}")
        prices.append(pd.read_parquet(file,columns=["da"])["da"])
        sources.append(dict(file=file.name,sha256=fingerprint))
    corrected=pd.concat(prices).rename("corrected_gate_da")
    if not corrected.index.is_unique or not panel.index.is_unique:raise ValueError("Duplicate UTC product")
    panel=panel.join(corrected)
    if panel.isna().any().any():raise ValueError("Missing corrected DA or component")
    if not panel.groupby(panel.index.normalize()).size().eq(24).all():raise ValueError("Incomplete UTC products")
    panel.to_parquet(HERE/"short-day-panel.parquet")
    pd.DataFrame(sources).to_csv(HERE/"short-day-sources.csv",index=False)

def score():
    """Compare each daily rule using fixed hourly cash flows at the same 20 MW size."""
    panel=pd.read_parquet(HERE/"short-day-panel.parquet")
    day=panel.index.normalize()
    panel["predicted_sales_hours"]=panel.v3_sell.le(panel.corrected_gate_da).groupby(day).transform("sum")
    gate=panel.predicted_sales_hours.ge(18)
    daytime=(panel.index.hour>=6)&(panel.index.hour<18)
    panel["gated"]=panel.mid.where(gate&daytime,panel.v3)
    panel["daytime"]=panel.mid.where(daytime,panel.v3)
    days=panel.groupby(day)[["v3","mid","daytime","gated"]].sum()
    days["forecast_sales"]=panel.predicted_sales_hours.groupby(day).first()
    days["active"]=days.forecast_sales.ge(18)
    days["actual_sales"]=panel.v3_mwh.lt(0).groupby(day).sum()
    days["vs_v3"]=days.gated-days.v3
    days["vs_mid"]=days.gated-days.mid
    days["vs_daytime"]=days.gated-days.daytime
    days.to_csv(HERE/"short-day-daily.csv")
    rows=[]
    for name,start,end in [("April","2025-04-01","2025-04-30"),("May","2025-05-01","2025-05-31"),
                           ("June 1–8","2025-06-01","2025-06-08"),("June 9–20","2025-06-09","2025-06-20"),
                           ("June 21 onward","2025-06-21",None),("All",None,None)]:
        x=days.loc[start:end]
        if x.empty:continue
        rows.append(dict(window=name,first=x.index.min().date(),last=x.index.max().date(),days=len(x),triggered=x.active.sum(),
                         vs_v3=x.vs_v3.sum(),vs_mid=x.vs_mid.sum(),vs_daytime=x.vs_daytime.sum(),
                         gated=x.gated.sum(),v3=x.v3.sum(),mid=x.mid.sum(),daytime=x.daytime.sum(),
                         worst_gated=x.gated.min(),worst_v3=x.v3.min(),worst_mid=x.mid.min(),
                         improve_active=(x.vs_v3>1).sum(),worsen_active=(x.vs_v3< -1).sum(),
                         vs_v3_ex_best=x.vs_v3.sum()-x.vs_v3.max()))
    comparisons=[]
    for entry in rows:
        x=days.loc[str(entry["first"]):str(entry["last"])]
        dates=len(x)
        for reference in ("v3","mid"):
            delta=x.daytime-x[reference]
            best=float(delta.max())
            total=float(delta.sum())
            equity=pd.concat([pd.Series([0.]),x.daytime.cumsum()],ignore_index=True)
            comparisons.append(dict(window=entry["window"],reference=reference,days=dates,daytime_eur=x.daytime.sum(),
                reference_eur=x[reference].sum(),delta=total,win=(delta>1).sum(),tie=(delta.abs()<=1).sum(),loss=(delta< -1).sum(),
                worst_delta=delta.min(),worst_date=delta.idxmin().date(),best_delta=best,best_date=delta.idxmax().date(),
                share_of_positive_gain=best/total if total>0 else None,ex_best=total-best,
                worst_day=x.daytime.min(),drawdown=(equity.cummax()-equity).max()))
    pd.DataFrame(comparisons).to_csv(HERE/"short-day-daytime-comparisons.csv",index=False)
    results=pd.DataFrame(rows)
    results.to_csv(HERE/"short-day-results.csv",index=False)
    print(results.round().to_string(index=False))

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--refresh",type=Path,help="Thermal archived inputs and curve folder")
    parser.add_argument("--end",help="Exclusive UTC date for source reconstruction")
    a=parser.parse_args()
    if a.refresh:prepare(a.refresh,a.end)
    score()
