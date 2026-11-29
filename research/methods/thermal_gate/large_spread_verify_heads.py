"""Recover daily native heads and retain only 24-hour matches to officially accepted native midpoints."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("component_dir","ledger","output","coverage"):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    sys.path.insert(0,str(a.component_dir))
    from components import checked, dataset, recover, threadpool_limits
    with sqlite3.connect(a.ledger.resolve().as_uri()+"?mode=ro",uri=True) as db:
        dates={}
        for (raw,) in db.execute("SELECT data FROM results WHERE complete=1 AND round_id NOT IN "
                                 "(SELECT round_id FROM trial_rounds)"):
            r=json.loads(raw)
            if not r or r.get("voided_by") or len(r["orders"])!=480:
                continue
            day=str(pd.Timestamp(r["orders"][0]["delivery_utc"]).date())
            if "2026-03-01"<=day<="2026-04-14":
                dates[day]=r["orders"]
    with threadpool_limits(limits=1):
        inputs=dataset()
        frames=[]
        logs=[]
        for day in sorted(dates,key=lambda d:(d[-2:],d[:7]),reverse=True):
            try:
                f=recover(day,inputs)
                err=checked(f,dates[day])
            except (KeyError,FileNotFoundError) as exc:
                logs.append(dict(day=day,status="missing",max_error=None))
                print(day,repr(exc)[:100],flush=True)
                continue
            verified=err<=0.000051
            logs.append(dict(day=day,status="matched" if verified else "different",max_error=err))
            if verified:
                frames.append(f.rename(columns={"native_spread":"sp_stale","native_da":"da_stale"}))
            print(day,round(err,6),verified,flush=True)
            if frames:
                pd.concat(frames).sort_index().to_parquet(a.output)
            pd.DataFrame(logs).sort_values("day").to_csv(a.coverage,index=False)
