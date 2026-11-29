"""Score only days with reconciled native heads and quantify threshold disagreement with monthly refits."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from large_spread_execution import report, score


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("ledger","verified","monthly","results","agreement"):
        p.add_argument(key,type=Path)
    p.add_argument("curves",type=Path,nargs="+")
    a=p.parse_args()
    exact=pd.read_parquet(a.verified)
    monthly=pd.read_parquet(a.monthly).sp_stale.reindex(exact.index)
    tape=score(a.ledger,a.curves,exact)
    report(tape,"verified").to_csv(a.results,index=False,float_format="%.7f")
    rows=[]
    common=exact.sp_stale
    for t in (12,15):
        actual=np.sign(common).where(common.abs()>t,0)
        proxy=np.sign(monthly).where(monthly.abs()>t,0)
        rows.append(dict(threshold=t,hours=len(common),exact_calls=(actual!=0).sum(),
                         monthly_calls=(proxy!=0).sum(),same_qualification_and_side=(actual==proxy).mean(),
                         same_side_calls=((actual!=0)&(actual==proxy)).sum(),
                         mean_abs_spread_error=(common-monthly).abs().mean()))
    pd.DataFrame(rows).to_csv(a.agreement,index=False,float_format="%.7f")
