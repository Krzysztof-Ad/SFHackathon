"""Summarize matched daily P&L, stress scenarios and moving-block uncertainty."""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent / "results"


def block_interval(days):
    """Percentile interval for paired mean EUR/day using seven-day circular blocks."""
    cash = np.array(days)
    n = len(cash)
    rng = np.random.default_rng(2811)
    starts = rng.integers(n, size=(5000, (n+6)//7))
    idx = ((starts[:,:,None] + np.arange(7)) % n).reshape(len(starts), -1)[:,:n]
    return np.quantile(cash[idx].mean(axis=1), [.025, .975])


def main():
    """Save scenario totals and paired differences from the three frozen periods."""
    summary, differences = [], []
    for stage in ("validation", "holdout", "live"):
        days = pd.read_csv(ROOT/f"{stage}_daily.csv").sort_values("day")
        for (method,model,cap),g in days.groupby(["method","model","cap"]):
            cash = g.pnl
            equity = np.r_[0,cash.cumsum()]
            total = cash.sum()
            summary.append(dict(stage=stage,method=method,model=model,cap=cap,days=len(g),
                                pnl=total,mwh=g.mwh.sum(),eur_mwh=total/g.mwh.sum() if g.mwh.sum() else 0,
                                positive_days=(cash>0).sum(),worst_day=cash.min(),
                                drawdown=(np.maximum.accumulate(equity)-equity).max(),
                                ex_best_five=total-cash.nlargest(5).sum(),
                                adverse_5=total-5*g.mwh.sum(),adverse_10=total-10*g.mwh.sum(),
                                adverse_20=total-20*g.mwh.sum(),active_hours=g.active.sum()))
        for method,s in days[days.cap==20].groupby("method"):
            wide=s.pivot(index="day",columns="model",values="pnl")
            for other in ["buy","sell","flat","hourly","revision","analog"]:
                diff=wide.conditional-wide[other]
                lo,hi=block_interval(diff)
                differences.append(dict(stage=stage,method=method,comparison=f"conditional - {other}",
                                        days=len(diff),mean_eur_day=diff.mean(),lo95=lo,hi95=hi))
    pd.DataFrame(summary).round(3).to_csv(ROOT/"risk.csv",index=False)
    pd.DataFrame(differences).round(3).to_csv(ROOT/"paired.csv",index=False)


if __name__=="__main__":
    main()
