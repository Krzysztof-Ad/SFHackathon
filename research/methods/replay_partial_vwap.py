"""Freeze IDA3 orders at 09:55 and price an explicit native whole-tape settlement."""

import argparse
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import load_workbook
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from replay_late_auctions import czech
from replay_trade_windows import read_tape, tape_path


DEV = [date(2026,m,d) for m in range(1,8) for d in (7,14,21)]
PRIMARY = [date(2026,m,d) for m in range(8,12) for d in (2,9,16,23)]
REPLICATION = [date(2026,m,24 if (m,d)==(11,26) else d) for m in range(8,12) for d in (5,12,19,26)]
MODELS = ("volume forecast", "remaining ridge", "conditional ridge")
CONTROLS = ("DA", "IDA2", "observed", "half IDA2", "half recent", "historical basis")
WIDTHS = (2,6,12)
LOCKED = {"DA": 6, "IDA2": 2, "observed": 2, "half IDA2": 12, "half recent": 2,
          "historical basis": 12, "volume forecast": 2}


def prices(book_path):
    """Read earlier auction prices, IDA3 price and local MWh by delivery date and quarter."""
    data = pd.DataFrame(czech([book_path]), columns=["day","q","auction","price","buy","sell"])
    rows = data.pivot(index=["day","q"], columns="auction", values=["price","buy","sell"])
    rows.columns = ["_".join(col) for col in rows.columns]
    book = load_workbook(book_path, read_only=True, data_only=True)
    da = [(row[0],row[1],row[3]) for row in book["DAM"].iter_rows(min_row=7,max_col=4,values_only=True)
          if isinstance(row[0],datetime) and isinstance(row[3],(float,int))]
    book.close()
    auction = pd.DataFrame(da, columns=["day","q","DA"]).set_index(["day","q"])
    return auction.join(rows, how="left")


def tape_summary(day, path, market):
    """Build the 09:55 features and separate mark/volume outcomes for each afternoon slot."""
    native, _ = read_tape(path, day)
    frame = market.loc[pd.Timestamp(day)].reindex(range(49,97)).copy()
    if frame.DA.isna().any():
        raise ValueError(f"Incomplete pre-gate day-ahead curve on {day}")
    stats = []
    for q in frame.index:
        start = (q-1)*900
        cutoff = start - (9*3600+55*60)
        gate = start - 10*3600
        energy = np.zeros(5)
        cash = np.zeros(5)
        for lead, mwh, price in native[q-1]:
            selected = [True, lead > cutoff, cutoff < lead <= cutoff+3600, lead <= cutoff, lead <= gate]
            energy[selected] += mwh
            cash[selected] += price*mwh
        marks = np.divide(cash,energy,out=np.full(5,np.nan),where=energy>0)
        stats.append((*marks,*energy))
    fields = ["whole","early","recent","remaining","post"]
    frame[fields+[f"v_{s}" for s in fields]] = np.array(stats)
    frame["anchor"] = frame.price_IDA2.fillna(frame.DA)
    frame["early"] = frame.early.fillna(frame.anchor)
    frame["recent"] = frame.recent.fillna(frame.early)
    frame["early_basis"] = frame.early-frame.anchor
    frame["recent_basis"] = frame.recent-frame.anchor
    frame["neighbor"] = frame.recent_basis.rolling(5,center=True,min_periods=1).median()
    frame["auction_move"] = frame.anchor-frame.DA
    frame["local"] = frame.anchor-frame.anchor.groupby((frame.index-1)//4).transform("mean")
    frame["sin"] = np.sin(2*np.pi*(frame.index-1)/96)
    frame["cos"] = np.cos(2*np.pi*(frame.index-1)/96)
    frame["log_volume"] = np.log1p(frame.v_early)
    frame["weekend"] = int(day.weekday()>=5)
    return frame.assign(day=pd.Timestamp(day)).reset_index()


def forecasts(train, now):
    """Return model centers and width multipliers in €/MWh from information available at 09:55."""
    volume = train.groupby("q").v_remaining.median()
    predicted_volume = now.q.map(volume).to_numpy()
    early_weight = now.v_early / (now.v_early + np.maximum(predicted_volume,.025))
    basis = train.assign(diff=train.whole-train.anchor).groupby("q")["diff"].median()
    recent = .5*(now.recent + now.anchor + now.neighbor)
    result = {
        "DA": (now.DA,1), "IDA2": (now.anchor,1), "observed": (now.early,1),
        "half IDA2": ((now.early+now.anchor)/2,1), "half recent": ((now.early+now.recent)/2,1),
        "historical basis": (now.anchor+now.q.map(basis).fillna(0),1),
        "volume forecast": (early_weight*now.early+(1-early_weight)*recent,1),
    }
    cols = ["early_basis","recent_basis","neighbor","anchor","auction_move","local","sin","cos",
            "log_volume","weekend"]
    hist = train.dropna(subset=["remaining","price_IDA3"])
    y = hist[["remaining","price_IDA3"]].to_numpy()-hist.anchor.to_numpy()[:,None]
    model = make_pipeline(StandardScaler(),Ridge(alpha=60))
    model.fit(hist[cols],np.clip(y,-180,180))
    future, auction = (now.anchor.to_numpy()[:,None]+model.predict(now[cols])).T
    final = early_weight*now.early+(1-early_weight)*future
    error = np.clip(y-model.predict(hist[cols]),-120,120)
    beta = np.clip(np.cov(error.T)[0,1]/max(np.var(error[:,1],ddof=1),1),-.5,.9)
    carry = (1-early_weight)*beta
    result["remaining ridge"] = (final,1)
    result["conditional ridge"] = (auction+(final-auction)/(1-carry),1/(1-carry))
    return result


def score(day, center, scale, width):
    """Return daily net for identical auction fills at both native settlement marks and cost stresses."""
    bid = np.clip(np.floor((center-width*scale)*100)/100,-9999,9999)
    ask = np.clip(np.ceil((center+width*scale)*100)/100,-9999,9999)
    buy = (day.price_IDA3<bid) & (day.buy_IDA3>=.25)
    sell = (day.price_IDA3>ask) & (day.sell_IDA3>=.25)
    side = buy.astype(int)-sell.astype(int)
    filled = buy|sell
    cash = []
    for mark in ("whole","post"):
        gross = (side*(day[mark]-day.price_IDA3)).fillna(-250)
        cash.append(float((gross[filled]-2).sum()*.025))
    n = filled.sum()
    return (*cash, cash[0]-8*.025*n, buy.sum()*.025, sell.sum()*.025,
            (filled & day.whole.isna()).sum(), (filled & day.post.isna()).sum())


def report(data, selection, days):
    """Print all controls, day-paired uncertainty and share of index volume already public."""
    cols = ["whole","post","stress","buy","sell","no_whole","no_post"]
    selected = pd.concat([data[(data.name==name)&(data.width==width)] for name,width in selection.items()])
    summary = selected.groupby("name")[cols].sum()
    winner = next(n for n in selection if n in MODELS)
    ref = summary.loc[list(CONTROLS),"whole"]
    best = ref.idxmax()
    daily = selected.pivot(index="day",columns="name",values="whole")
    delta = daily[winner]-daily[best]
    rng = np.random.default_rng(17)
    draw = sum(rng.choice(x,size=(10000,len(x))).sum(axis=1) for _,x in delta.groupby(delta.index.month))
    curve = np.r_[0,daily[winner].cumsum()]
    v = days.v_early/days.v_whole.replace(0,np.nan)
    print(summary.round(3).to_string(), "\nzero = 0 across all columns")
    print("date count, active controls beaten/median, best, delta, paired wins, 95% total", len(daily),
          int((summary.loc[winner,"whole"]>ref).sum()), round(ref.median(),3),best,round(delta.sum(),3),
          int((delta>0).sum()),np.quantile(draw,[.025,.975]).round(3))
    print("whole €/MWh, worst, drawdown, positive dates, best day/net", round(daily[winner].sum()/
          (summary.loc[winner,"buy"]+summary.loc[winner,"sell"]),3),round(daily[winner].min(),3),
          round((np.maximum.accumulate(curve)-curve).max(),3),int((daily[winner]>0).sum()),
          round(daily[winner].max()/daily[winner].sum(),3) if daily[winner].sum()>0 else None)
    print("eligible slots / preprint slots, share MWh observed ratio and slot median, no whole/post",
          len(days), days.v_early.gt(0).sum(),round(days.v_early.sum()/days.v_whole.sum(),4),round(v.median(),4),
          days.whole.isna().sum(),days.post.isna().sum())
    print("Monthly cash:\n",daily.groupby(daily.index.month).sum().round(2).to_string())


def run(args):
    """Fit the development-only model and evaluate development or the fixed held-out date list."""
    market = prices(args.workbook)
    def load(dates):
        return pd.concat([tape_summary(d,tape_path(args.folder,d,args.download),market) for d in dates],
                         ignore_index=True)
    dev = load(DEV)
    if args.stage == "development":
        current = dev[dev.day>=pd.Timestamp("2026-04-01")]
    else:
        if LOCKED is None:
            raise ValueError("Freeze the selection before opening held-out tapes")
        current = load(PRIMARY if args.stage=="primary" else REPLICATION)
    records = []
    for when,group in current.groupby("day"):
        train = dev[dev.day<when]
        for name,(center,scale) in forecasts(train,group).items():
            for width in WIDTHS:
                if args.stage=="development" or LOCKED.get(name)==width:
                    records.append((when,name,width,*score(group,center,scale,width)))
    cols = ["day","name","width","whole","post","stress","buy","sell","no_whole","no_post"]
    data = pd.DataFrame(records,columns=cols)
    selection = LOCKED
    if args.stage=="development":
        totals = data.groupby(["name","width"]).whole.sum().unstack()
        name = totals.loc[list(MODELS)].max(axis=1).idxmax()
        selection = {n:int(totals.loc[n].idxmax()) for n in (*CONTROLS,name)}
        print("All development candidate cash by width:\n",totals.round(2).to_string())
    print("Selection",selection)
    report(data,selection,current)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=["development","primary","replication"])
    parser.add_argument("workbook")
    parser.add_argument("folder",type=Path)
    parser.add_argument("--download",action="store_true",help="Retrieve missing OTE daily tapes.")
    run(parser.parse_args())
