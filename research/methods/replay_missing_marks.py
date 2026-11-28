"""Audit the frozen Slovak orders on days chosen entirely using pre-gate information."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from replay_adaptive_strategies import neutral_pairs
from replay_external_spreads import capped_positions, forecast, hour_positions, load_prices


def offers(signals, common, hurdle=2):
    """Return signed 1 MWh orders. A rule with unavailable pre-gate inputs stays flat."""
    orders = {}
    ranks = {'hybrid':'hybrid', 'mean':'mean', 'median':'median', 'last week':'last week',
             'daily pairs':'mean', 'hour pairs spread':'mean', 'hour pairs DA':'negative DA shape'}
    ready = pd.concat([s.notna().all(axis=1) for s in signals.values()], axis=1).all(axis=1)
    for name, source in ranks.items():
        signal = signals[source]
        available = ready if common else signal.notna().all(axis=1)
        signal = signal.where(available, 0)
        if name == 'daily pairs':
            order = neutral_pairs(signal, hurdle).to_numpy()
        elif name.startswith('hour pairs'):
            order = hour_positions(signal.to_numpy(), hurdle)
        else:
            order = capped_positions(signal.to_numpy(), hurdle)
        orders[name] = order
    return orders


def report(da, intraday, start, end):
    """Keep every ordinary day, even when untraded quarters lack an intraday index."""
    _, signals = forecast(da, intraday)
    dates = pd.date_range(start, end)
    dates = dates[~dates.strftime('%Y-%m-%d').isin(['2026-03-29','2026-10-25'])]
    actual = (intraday-da).loc[dates].to_numpy()
    signals = {k:s.loc[dates] for k,s in signals.items()}
    if da.loc[dates].isna().any().any():
        raise ValueError('An auction clearing price is missing on a decision date')
    for common in [True, False]:
        print(start, end, 'common input gate' if common else 'own input gate',len(dates),'ordinary dates')
        records = []
        for name, orders in offers(signals,common).items():
            volume = np.abs(orders)
            missing = np.where(np.isnan(actual),volume,0)
            daily = (np.nan_to_num(actual)*orders-2*volume).sum(axis=1)
            total = daily.sum()
            records.append([name,(volume.sum(axis=1)>0).sum(),volume.sum(),missing.sum(),total,
                            total-50*missing.sum(),total-250*missing.sum(),
                            total-50*missing.sum()-8*volume.sum()])
        print(pd.DataFrame(records, columns=['name','active days','MWh','no mark MWh',
                       'net neutral','net -50','net -250','net -50 fee10']).round(2).to_string(index=False))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('--end',default='2026-11-27')
    args = p.parse_args()
    panels = load_prices(args.cache,args.end)
    report(*panels, '2026-01-01', '2026-10-31')
    if args.end >= '2026-11-01':
        report(*panels, '2026-11-01', args.end)
