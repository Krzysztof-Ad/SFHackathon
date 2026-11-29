"""Plot cumulative fixed-settlement curve replay on the two out-of-sample windows."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter

HERE = Path(__file__).resolve().parent


def main():
    """Save a common-scale historical and live-curve comparison in thousands of euros."""
    palette = {"conditional": ("Conditional", "#194939"), "revision": ("Revision", "#1c63a0"),
               "analog": ("Analog", "#b35517"), "buy": ("Always buy", "#858585"),
               "incumbent_actual": ("Incumbent actual", "#7f4778")}
    fig, axes = plt.subplots(1, 2, figsize=(10,4.2), sharey=True, layout="constrained")
    lines={}
    for ax,stage,title in zip(axes,["holdout","live"],["Historical holdout","Released live auctions"]):
        data=pd.read_csv(HERE/"results"/f"{stage}_daily.csv",parse_dates=["day"])
        wide=data.query("method=='curves' and cap==20").pivot(index="day",columns="model",values="pnl")
        for model,(label,color) in palette.items():
            if model in wide:
                line,=ax.plot(wide.index,wide[model].cumsum()/1000,color=color,label=label,
                              lw=2.4 if model=="conditional" else 1.6,
                              linestyle="--" if model in {"buy","incumbent_actual"} else "-")
                lines[model]=line
        ax.axhline(0,color="0.5",lw=.7)
        ax.grid(axis="y",alpha=.22)
        ax.spines[["top","right"]].set_visible(False)
        ax.set_title(title,loc="left",weight="bold")
        ax.xaxis.set_major_locator(mdates.MonthLocator(bymonthday=1))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda x,pos:f"{x:,.0f}"))
    axes[0].set_ylabel("Cumulative P&L (€ thousands)")
    fig.legend(lines.values(), [v.get_label() for v in lines.values()],loc="outside lower center",
               frameon=False,ncol=5)
    fig.savefig(HERE/"results"/"cumulative.png",dpi=160)
    plt.close(fig)


if __name__=="__main__":
    main()
