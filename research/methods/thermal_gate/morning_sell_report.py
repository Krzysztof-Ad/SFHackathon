"""Report full-book native and reduced-sell cash for pre-March and March/April released auctions."""

import argparse
import json
from pathlib import Path

import pandas as pd


def summary(x):
    """Summarize matched EUR differences, two-best-day sensitivity and ex-post spread attribution."""
    periods = {"all": x, "before_March": x[x.hour < "2026-03-01"],
               "March_April": x[x.hour >= "2026-03-01"]}
    rows = []
    for period, block in periods.items():
        for (win, fraction), part in block.groupby(["window","fraction"]):
            d = part.groupby(part.hour.dt.date).sum(numeric_only=True)
            total = d.sum()
            rows.append(dict(period=period, window=win, sell_fraction=fraction, days=len(d),
                             native=total.native, modified=total.native+total.gain, gain=total.gain,
                             change_mwh=total.changed, stress=total.stress, fb=total.feedback_gain,
                             fb_stress=total.feedback_stress, ex2=total.gain-d.gain.nlargest(2).sum(),
                             wins=int((d.gain>0.01).sum()), negative=total.negative,
                             positive_to_50=total.positive_to_50, above_50=total.above_50))
    return pd.DataFrame(rows)


def public_windows(x, boards):
    """Compare counterfactual cash with the actual team and third-place cutoff on matched releases."""
    snapshots = {}
    for file in boards.glob("????-??-??.json"):
        b = json.loads(file.read_text())
        snapshots[pd.Timestamp(b["as_of_simulated_at"])] = b["entries"]
    cumulative = []
    for (win,fraction), part in x.groupby(["window","fraction"]):
        part = part.set_index("hour").sort_index()
        for end, board in sorted(snapshots.items()):
            start = end-pd.Timedelta(days=1)
            if start not in snapshots:
                continue
            hours = pd.date_range(start,end,inclusive="left",freq="h")
            if not hours.isin(part.index).all():
                continue
            old = snapshots[start]
            ours = lambda b: next(e["released_pnl_eur"] for e in b if e["team_name"]=="2Good2BeTrue")
            delta = ours(board)-ours(old)
            z = part.loc[hours]
            if abs(z.native.sum()-delta)>3:
                continue
            third = board[2]["released_pnl_eur"]-old[2]["released_pnl_eur"]
            cumulative.append((win,fraction,str(end.date()),delta,delta+z.feedback_gain.sum(),third))
    return pd.DataFrame(cumulative,columns=["window","sell_fraction","end","team","modified_fb","third"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("hourly","boards","summary","windows"):
        p.add_argument(key,type=Path)
    a = p.parse_args()
    data = pd.read_parquet(a.hourly)
    summary(data).to_csv(a.summary,index=False,float_format="%.4f")
    public_windows(data,a.boards).to_csv(a.windows,index=False,float_format="%.4f")
