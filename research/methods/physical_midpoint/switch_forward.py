"""Score the precommitted head-gap hypothesis using component books from later midpoint receipts."""
from hashlib import sha256
import json

import numpy as np
import pandas as pd
from capture import HERE

def evaluate():
    rule_path=HERE/"switch-frozen.json"
    pre=json.loads((HERE/"switch-precommit.json").read_text())
    if sha256(rule_path.read_bytes()).hexdigest()!=pre["rule_sha256"]:
        raise ValueError("Frozen selection changed")
    cfg=json.loads(rule_path.read_text())
    if cfg["name"]!="headgap_high":raise ValueError("Unrecognized switch hypothesis")
    grades=pd.read_parquet(HERE/"hourly.parquet").set_index("delivery_utc")
    rows=[]
    for path in sorted((HERE/"receipts").glob("receipt-*.json")):
        r=json.loads(path.read_text())
        if pd.Timestamp(r["server_before"])<=pd.Timestamp(pre["server_after_rule_save"]):continue
        component=path.with_name("physical-"+r["day"]+".parquet")
        if sha256(component.read_bytes()).hexdigest()!=r["physical_sha256"]:raise ValueError("Physical source changed")
        f=pd.read_parquet(component)
        if not f.index.isin(grades.index).all():continue
        g=grades.loc[f.index].copy()
        g["gap"]=(f.sp2physical-f.sp4).abs()
        g["use_physical"]=g.gap>=cfg["threshold"]
        g["switch_cash"]=g.physical_cash.where(g.use_physical,g.v3_cash)
        g["switch_gross"]=g.physical_gross.where(g.use_physical,g.v3_gross)
        rows.append(g)
    if not rows:return
    x=pd.concat(rows)
    x=x[["day","gap","use_physical","switch_cash","switch_gross","v3_cash","physical_cash","mid_cash"]]
    x.to_parquet(HERE/"switch-forward.parquet")
    daily=x.groupby("day")[["use_physical","switch_cash","switch_gross","v3_cash","physical_cash","mid_cash"]].sum()
    daily["delta_mid"]=daily.switch_cash-daily.mid_cash
    daily["delta_v3"]=daily.switch_cash-daily.v3_cash
    daily.to_csv(HERE/"switch-forward-daily.csv")
    print(daily.round().to_string())

if __name__=="__main__":evaluate()
