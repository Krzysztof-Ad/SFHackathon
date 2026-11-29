"""Secondary test of the all-commodity ablation selected from validation diagnostics."""
import pandas as pd

from compare import COLS, LABELS, PERIODS, RESULTS, panels, replay
from sfhackathon.fresh_market_conditional import orders


def main():
    """Refit one fixed ablation and replay on the original evaluation dates at 20 MW per side."""
    chunks = []
    for stage in ("holdout", "live"):
        start,_ = PERIODS[stage]
        x,y=panels(stage)
        dates=pd.read_parquet(RESULTS/f"{stage}_books.parquet").xs("conditional").index
        x.loc[:,["gas","coal","co2"]]=float("nan")
        cutoff=min(pd.Timestamp(start,tz="UTC")-pd.Timedelta(days=1),pd.Timestamp("2024-12-31",tz="UTC"))
        train=(x.index<cutoff)&y[LABELS[:3]].notna().all(axis=1)
        book=orders(x.loc[train],y.loc[train],x.loc[dates])[COLS]
        for side in ("buy","sell"):
            book[side+"_limit"]=book[side+"_limit"].clip(-500,1200)
        h=replay({"no_quotes":book},y,stage)
        g=h[(h.model=="no_quotes")&(h.method=="curves")].groupby(h.time.dt.date).pnl.sum()
        chunks.append(g.rename("pnl").rename_axis("day").reset_index().assign(stage=stage))
    result=pd.concat(chunks)
    result.to_csv(RESULTS/"commodity_followup.csv",index=False)
    print(result.groupby("stage").pnl.sum())


if __name__=="__main__":
    main()
