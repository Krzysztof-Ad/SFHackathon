"""Replay pre-submitted IDA2 limit bids and the offsetting IDA3 auction order."""

import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
import pandas as pd
from openpyxl import load_workbook
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def download(cache, route, start, end, **parameters):
    """Return cached OKTE bytes for inclusive date bounds, logging each response hash."""
    query = urlencode(dict(deliveryDayFrom=start, deliveryDayTo=end, **parameters))
    file = cache / f"{route.replace('/', '-')}-{start}-{end}"
    if not file.exists():
        with urlopen(f"https://isot.okte.sk/api/v1/{route}?{query}", timeout=45) as response:
            payload = response.read()
        file.write_bytes(payload)
    payload = file.read_bytes()
    print(f"{file.name} {len(payload)} {hashlib.sha256(payload).hexdigest()}\n", end="")
    return payload


def czech(paths):
    """Read the three OTE auction results and local side volumes (MWh) per quarter."""
    records = []
    for path in paths:
        book = load_workbook(path, read_only=True, data_only=True)
        for row in book['IDA CZ'].iter_rows(min_row=7, max_col=28, values_only=True):
            day, period = row[:2]
            if isinstance(day, datetime) and day >= datetime(2025, 10, 1):
                for start, name in [(3, 'IDA1'), (12, 'IDA2'), (21, 'IDA3')]:
                    if isinstance(row[start + 6], (int, float)) and row[start + 5]:
                        records.append((day, period, name, row[start + 6],
                                        row[start], row[start + 1]))
        book.close()
    return records


def slovak(folder):
    """Cache OKTE final auction records in five-day batches. Convert local MW to MWh."""
    folder.mkdir(parents=True, exist_ok=True)
    dates = pd.date_range('2025-10-01', '2026-11-27')
    def read_batch(bounds):
        first, last = (str(d.date()) for d in bounds)
        rows = json.loads(download(folder, 'ida/results', first, last))
        return [(r['deliveryDay'], r['period'], r['auction'], r['price'],
                 r['purchaseSuccessfulVolume'] / 4, r['saleSuccessfulVolume'] / 4)
                for r in rows if r['publicationStatus'] == 'final' and r['price'] is not None]
    with ThreadPoolExecutor(max_workers=4) as pool:
        parts = pool.map(read_batch, [(g[0], g[-1]) for i in range(0, len(dates), 5)
                                      if len(g := dates[i:i+5])])
        return [r for part in parts for r in part]


def design(records):
    """Return afternoon slots, first-auction curve features, and realized auction outcomes."""
    rows = pd.DataFrame(records, columns=['day', 'slot', 'auction', 'price', 'buy', 'sell'])
    rows['day'] = pd.to_datetime(rows.day)
    days = rows.day.drop_duplicates().sort_values()
    # Slot 49 means noon on regular days. Check dates from the actual local clock.
    ordinary = [d for d in days if (d.tz_localize('Europe/Prague') +
                pd.Timedelta(days=1)).hour == 0]
    rows = rows[rows.day.isin(ordinary) & rows.slot.between(49, 96)]
    frame = rows.pivot(index=['day','slot'], columns='auction', values=['price','buy','sell'])
    frame.columns = [f'{field}_{name}' for field, name in frame.columns]
    frame = frame.reset_index()
    # Only the already published first auction determines signal availability.
    frame = frame[frame.price_IDA1.notna()].copy()
    first = frame.price_IDA1
    frame['hour'] = (frame.slot - 1) // 4
    frame['quarter'] = (frame.slot - 1) % 4
    hour = frame.groupby(['day','hour']).price_IDA1.transform('mean')
    daily = frame.groupby('day').price_IDA1.transform('mean')
    curve = frame.pivot_table(index='day', columns='hour', values='price_IDA1')
    ramp = curve.diff(axis=1).fillna(0)
    frame['ramp'] = [ramp.loc[d,h] for d,h in zip(frame.day,frame.hour)]
    frame['local'] = first - hour
    frame['level'] = hour - daily
    frame['daily'] = daily
    frame['weekend'] = (frame.day.dt.dayofweek >= 5).astype(int)
    frame['summer'] = np.cos(2*np.pi*(frame.day.dt.dayofyear-172)/365.25)
    frame['clock'] = np.sin(2*np.pi*(frame.hour-12)/24)
    frame['clock_cos'] = np.cos(2*np.pi*(frame.hour-12)/24)
    return frame


def quotes(training, current):
    """Calculate EUR/MWh buy ceilings and sell floors before the second auction."""
    features = ['local','level','daily','ramp','weekend','summer','clock','clock_cos']
    x = pd.concat([training, current])
    slot_codes = pd.get_dummies(pd.Categorical(x.slot, categories=range(49,97)), dtype=float)
    X = np.column_stack((x[features], slot_codes))
    n = len(training)
    p = training.price_IDA1.to_numpy()
    residuals = training[['price_IDA2','price_IDA3']].to_numpy() - p[:, None]
    model = make_pipeline(StandardScaler(), Ridge(alpha=200))
    model.fit(X[:n], np.clip(residuals, -200, 200))
    err = np.clip(residuals - model.predict(X[:n]), -120, 120)
    beta = np.clip(np.cov(err.T)[0,1] / max(np.var(err[:,0], ddof=1), 1), -.5, .9)
    now = current.price_IDA1.to_numpy()
    loc2, loc3 = (now[:,None] + model.predict(X[n:])).T
    center = loc2 + (loc3-loc2)/(1-beta)
    def bands(mid, width):
        return np.floor(100*(mid-width))/100, np.ceil(100*(mid+width))/100
    basis = training.assign(basis=residuals[:,1]).groupby('slot').basis.median()
    hist = (training.price_IDA3-training.price_IDA2).groupby(training.slot).mean()
    directional = current.slot.map(hist).to_numpy()
    return {
        'conditional ridge': bands(center, 4/(1-beta)),
        'first auction 2': bands(now, 2),
        'first auction 15': bands(now, 15),
        'first auction 40': bands(now, 40),
        'rolling median basis': bands(now+current.slot.map(basis).fillna(0).to_numpy(), 4),
        'ridge fair value': bands(loc3, 4),
        'rolling direction': (np.where(directional>2,9999,-9999),
                              np.where(directional< -2,-9999,9999)),
        'zero': (np.full(len(current),-9999.),np.full(len(current),9999.)),
    }


def replay(frame, first, last):
    """Price paper fills for 0.1 MW, capped at 10% of each locally cleared same side."""
    reports = []
    for month in pd.date_range(first[:7]+'-01',last,freq='MS'):
        training = frame[frame.day.between(month-pd.Timedelta(days=84),month-pd.Timedelta(days=1))]
        training = training.dropna(subset=['price_IDA2','price_IDA3'])
        current = frame[frame.day.between(max(month,pd.Timestamp(first)),
                      min(month+pd.offsets.MonthEnd(),pd.Timestamp(last)))].copy()
        if len(training)<1000 or current.empty:
            continue
        second = current.price_IDA2
        third = current.price_IDA3
        for name,(bid,ask) in quotes(training,current).items():
            side = (second < np.clip(bid,-9999,9999)).astype(int) - (second > np.clip(ask,-9999,9999)).astype(int)
            entry_depth = np.where(side>0,current.buy_IDA2,current.sell_IDA2)
            exit_depth = np.where(side>0,current.sell_IDA3,current.buy_IDA3)
            # A minimum tradable lot must fit the participation cap at each auction.
            entered = (side!=0) & (np.nan_to_num(entry_depth)>=.25)
            closed = entered & third.notna() & (np.nan_to_num(exit_depth)>=.25)
            gross = np.where(closed,side*(third-second),np.where(entered,-250,0)) * .025
            result = pd.DataFrame(dict(day=current.day, policy=name,
                mwh=entered.astype(float)*.025, residual=(entered & ~closed).astype(float)*.025,
                net=gross-2*entered*.025, stress=gross-10*entered*.025))
            reports.append(result.groupby(['day','policy']).sum())
    return pd.concat(reports).groupby(level=['day','policy']).sum()


def report(results, start, end):
    """Print per-rule cash, fills, downside and paired seven-day-block uncertainty."""
    r = results.loc[start:end]
    daily = r.net.unstack()
    sums = r.groupby(level='policy').sum()
    sums['per_MWh'] = sums.net/sums.mwh
    sums['worst'] = daily.min()
    sums['drawdown'] = (daily.cumsum().cummax().clip(lower=0)-daily.cumsum()).max()
    print(start,end,'days',len(daily),'\n',sums.round(3).to_string())
    active = sums.drop(['zero','conditional ridge'])
    top = active.net.idxmax()
    print('wins', (sums.loc['conditional ridge','net']>active.net).sum(), 'of',len(active),
          'median',active.net.median(),'strongest',top)
    print(daily.groupby(daily.index.to_period('M')).sum().round(2).to_string())
    difference = (daily['conditional ridge']-daily[top]).to_numpy()
    rng = np.random.default_rng(73)
    starts = rng.integers(len(daily),size=(10000,(len(daily)+6)//7))
    ix = ((starts[:,:,None]+np.arange(7))%len(daily)).reshape(10000,-1)[:,:len(daily)]
    print('paired total vs strongest 95%', np.quantile(difference[ix].sum(axis=1),[.025,.975]))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--cz',nargs=2)
    group.add_argument('--sk',type=Path)
    args = parser.parse_args()
    data = design(czech(args.cz) if args.cz else slovak(args.sk))
    end = '2026-11-25' if args.cz else '2026-11-27'
    scored = replay(data,'2026-01-01', end)
    report(scored,'2026-01-01','2026-10-31')
    report(scored,'2026-11-01',end)
