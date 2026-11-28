"""Audit the frozen Slovak orders on days chosen entirely using pre-gate information."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from replay_strategy_selection import simultaneous_intervals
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
        policy_cash = {}
        for name, orders in offers(signals,common).items():
            volume = np.abs(orders)
            missing = np.where(np.isnan(actual),volume,0)
            daily = (np.nan_to_num(actual)*orders-2*volume).sum(axis=1)
            policy_cash[name] = daily - 50*missing.sum(axis=1)
            total = daily.sum()
            records.append([name,(volume.sum(axis=1)>0).sum(),volume.sum(),missing.sum(),total,
                            total-50*missing.sum(),total-250*missing.sum(),
                            total-50*missing.sum()-8*volume.sum()])
        print(pd.DataFrame(records, columns=['name','active days','MWh','no mark MWh',
                       'net neutral','net -50','net -250','net -50 fee10']).round(2).to_string(index=False))
        if not common:
            full_days = pd.date_range(start, end)
            cash = pd.DataFrame(policy_cash, index=dates).reindex(full_days, fill_value=0)
            controls = cash.drop(columns='hybrid')
            differences = controls.rsub(cash.hybrid, axis=0)
            for block in [7, 14]:
                intervals = simultaneous_intervals(differences, block)
                print('Hybrid minus six active policies, EUR per calendar day, block', block)
                print(intervals[['delta', 'family_low', 'family_high']].round(2).to_string())
            return cash


def plot_cash(windows, path):
    """Plot cumulative euro cash at the individual gate, resetting at each evaluation window."""
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    from matplotlib.ticker import StrMethodFormatter

    with plt.rc_context({'font.size':10, 'axes.spines.top':False, 'axes.spines.right':False}):
        fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.5), gridspec_kw={'width_ratios':[2,1]})
        lines = [('hybrid','Hybrid','#126352'), ('mean','Four-week mean','#305d9c'),
                 ('median','Four-week median','#b46523'), ('hour pairs DA','Auction-shape pairs','#75588e')]
        for ax, cash, title in zip(axes, windows,['January–October','November 1–27']):
            for key, label, color in lines:
                ax.plot(cash.index, cash[key].cumsum(), label=label, color=color,
                        linewidth=2.2 if key=='hybrid' else 1.45)
            ax.set_title(title,loc='left')
            ax.yaxis.set_major_formatter(StrMethodFormatter('€{x:,.0f}'))
            ax.axhline(0, color='gray', lw=.7)
            ax.grid(axis='y', alpha=.2)
            ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=3,maxticks=6))
            ax.xaxis.set_major_formatter(mdates.DateFormatter('%d %b'))
        fig.suptitle('Slovak auction-to-intraday cash on every calendar date',x=.07,ha='left',fontweight='bold')
        fig.legend(*axes[0].get_legend_handles_labels(),loc='lower center',ncol=4,frameon=False)
        fig.tight_layout(rect=[0,.08,1,.94])
        fig.savefig(path,dpi=165,bbox_inches='tight')
        plt.close(fig)



if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('--end',default='2026-11-27')
    p.add_argument('--plot',type=Path,help='Write the two-window cumulative cash figure')
    args = p.parse_args()
    panels = load_prices(args.cache,args.end)
    first = report(*panels, '2026-01-01', '2026-10-31')
    if args.end >= '2026-11-01':
        second = report(*panels, '2026-11-01', args.end)
        if args.plot:
            plot_cash([first, second], args.plot)
