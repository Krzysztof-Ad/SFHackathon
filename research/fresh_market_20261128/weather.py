"""Study zero-team renewable forecast errors and spreads from the raw archive."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


PRICE = 'day_ahead_price_eur_mwh'
RT = 'realised_price_eur_mwh'
SPREAD = 'spread_eur_mwh'
TECH = ('solar', 'wind', 'load')
PROVIDERS = range(1, 5)


def load_history(root):
    """Return discovery hourly rows and gate-filtered quarter-hour forecasts."""
    manifest = json.loads((root / 'manifest.json').read_text())
    cutoff = pd.Timestamp(manifest['visibility_cutoff_utc']).floor('D')
    first = pd.to_datetime(manifest['history_start'], utc=True)
    days = pd.date_range(first, cutoff, inclusive='left')
    stop = min(days[int(0.65 * len(days))], pd.Timestamp('2024-07-01', tz='UTC'))
    prices = pd.read_parquet(
        root / 'prices_hourly', filters=[('delivery_utc', '<', stop)]
    ).set_index('delivery_utc').sort_index()
    days_in_sample = prices.index.floor('D')
    observed = prices.groupby(days_in_sample)[RT].count()
    prices = prices.loc[days_in_sample.isin(observed[observed.eq(24)].index)].copy()
    raw = pd.read_parquet(
        root / 'forecasts', filters=[('value_date_utc', '<', stop)]
    )
    delivery_day = raw.value_date_utc.dt.floor('D')
    raw = raw[delivery_day.isin(prices.index.floor('D').unique())].copy()
    gate = raw.value_date_utc.dt.floor('D') - pd.Timedelta(hours=12)
    raw['age'] = (gate - raw.create_date_utc).dt.total_seconds() / 3600
    print('Archive full calendar days', len(days), 'discovery cutoff', stop,
          'observed days', prices.index.floor('D').nunique(), 'hours', len(prices))
    print('Raw issue ages', raw.age.value_counts().sort_index().to_dict())
    raw = raw.loc[raw.age.ge(0)].copy()
    raw['hour'] = raw.value_date_utc.dt.floor('h')
    return prices, raw


def make_inputs(p, raw):
    """Attach comparable hourly vintages and assigned calendar controls."""
    keys = ['hour', 'technology', 'forecaster', 'age']
    ag = raw.groupby(keys).value_mw.agg(['mean', 'count', 'min', 'max'])
    hist = ag['mean'].where(ag['count'].eq(4)).unstack(keys[1:])
    print('Quarter-hour key duplicates', raw.duplicated(keys + ['value_date_utc']).sum(),
          'provider-run-hour missing or partial', int(hist.isna().sum().sum()),
          'of', hist.size)
    profiles = (ag['max'] - ag['min']).where(ag['count'].eq(4)).unstack(keys[1:])
    p['hour'] = p.index.hour
    p['month'] = p.index.strftime('%Y-%m')
    p['weekend'] = p.index.dayofweek >= 5
    p['band'] = pd.cut(p.hour, [-1, 5, 9, 14, 18, 23],
                       labels=['00–05', '06–09', '10–14', '15–18', '19–23'])
    p['week'] = (p.index - p.index.min()).days // 7
    for t in TECH:
        for age in (17, 9, 1):
            cols = []
            for k in PROVIDERS:
                source = t, f'forecaster_{k}', age
                column = f'{t}{k}_{age}'
                p[column] = hist[source]
                cols.append(column)
            if age == 1:
                official = [f'{t}_forecaster_{k}' for k in PROVIDERS]
                diff = (p[cols].to_numpy() - p[official].to_numpy())
                print(t, 'max raw-latest vs brief MW delta', np.nanmax(np.abs(diff)),
                      'missing discrepancy', (np.isnan(p[cols].to_numpy()) !=
                                               np.isnan(p[official].to_numpy())).sum())
                p[f'{t}_disagree'] = p[cols].std(axis=1)
                p[f'{t}_p2_gap'] = p[cols[1]] - p[cols].drop(columns=cols[1]).mean(axis=1)
                p[f'{t}_swing'] = profiles[t].xs(1, level='age', axis=1).mean(axis=1)
            p[f'{t}_{age}'] = p[cols].mean(axis=1)
            if age == 1:
                p[f'{t}_median'] = p[cols].median(axis=1)
        p[f'{t}_rev'] = p[f'{t}_1'] - p[f'{t}_17']
        p[f'{t}_rev_mid'] = p[f'{t}_1'] - p[f'{t}_9']
        truth = 'demand_mw' if t == 'load' else f'{t}_mw'
        p[f'{t}_err'] = p[f'{t}_1'] - p[truth]
        p[f'{t}_abs'] = p[f'{t}_err'].abs()
    p['net'] = p.load_1 - p.solar_1 - p.wind_1
    p['net_err'] = p.solar_err + p.wind_err - p.load_err
    p['therm_err'] = p.thermal_announced_mw - p.thermal_available_mw
    p['spread_abs'] = p[SPREAD].abs()
    p['spread_gt30'] = p['spread_abs'].gt(30).where(p[SPREAD].notna()) * 100
    p['light'] = p.solar_1 >= 100
    return p


def accuracy(p):
    """Print forecast bias, MAE, and RMSE against realised renewable potential."""
    for t in ('solar', 'wind'):
        truth = p[f'{t}_mw']
        sample = p.light if t == 'solar' else truth.notna()
        rows = {}
        columns = [f'{t}{k}_{age}' for age in (17, 9, 1) for k in PROVIDERS]
        columns += [f'{t}_{age}' for age in (17, 9, 1)] + [f'{t}_median']
        paired = p.loc[sample, columns].dropna()
        for col in columns:
            error = paired[col] - truth.loc[paired.index]
            rows[col] = [len(error), error.mean(), error.abs().mean(), np.sqrt(error.pow(2).mean())]
        print(pd.DataFrame.from_dict(rows, orient='index', columns=['n','bias','mae','rmse']).round(1))


def contrasts(p, feature, outcomes, *, extra_control=None):
    """Contrast mean outcomes by feature quartiles within each calendar stratum."""
    rows = p.dropna(subset=[feature, *outcomes]).copy()
    controls = ['month', 'hour', 'weekend']
    if extra_control:
        rows['extra'] = rows.groupby(controls)[extra_control].rank(method='average', pct=True) > .5
        controls += ['extra']
    grouper = rows.groupby(controls)
    rank = (grouper[feature].rank(method='average') - 0.5) / grouper[feature].transform('size')
    named = rows[outcomes].sub(grouper[outcomes].transform('mean'))
    named['high'] = rank >= .75
    named['low'] = rank <= .25
    named['week'] = rows.week
    high, low = named[named.high], named[named.low]
    weeks = np.sort(named.week.unique())
    draw = np.random.default_rng(128).integers(0, len(weeks), (1000, len(weeks)))

    def samples(bucket):
        by_week = bucket.groupby('week')[outcomes].agg('sum').reindex(weeks, fill_value=0)
        count = bucket.groupby('week').size().reindex(weeks, fill_value=0)
        return by_week.to_numpy()[draw].sum(axis=1) / count.to_numpy()[draw].sum(axis=1)[:, None]

    effect = high[outcomes].mean() - low[outcomes].mean()
    if min(len(high), len(low)) == 0:
        return str((len(low), len(high)))
    lo, hi = np.quantile(samples(high) - samples(low), [.025, .975], axis=0)
    result = ' '.join(f'{v:+.2f} [{a:+.2f},{b:+.2f}]' for v, a, b in zip(effect, lo, hi))
    gap = rows.loc[high.index, feature].mean() - rows.loc[low.index, feature].mean()
    return f'{len(low)}/{len(high)} gap={gap:.0f} {result}'


def rolling_comparison(p):
    """Fit only prior months and score each subsequent month through March 2024."""
    calendar = pd.get_dummies(p.hour, prefix='hour', dtype=float)
    calendar['weekend'] = p.weekend.astype(float)
    for period in (1, 2):
        phase = 2 * np.pi * p.index.dayofyear / 365.25 * period
        calendar[f'sin{period}'] = np.sin(phase)
        calendar[f'cos{period}'] = np.cos(phase)
    unconditional = list(calendar.columns)
    design = calendar.join(p.drop(columns=['hour', 'weekend']))
    level = ['solar_1', 'wind_1', 'load_1', 'thermal_announced_mw',
             'solar_installed_mw', 'wind_installed_mw']
    revision = ['solar_rev', 'solar_rev_mid', 'wind_rev', 'wind_rev_mid']
    load_revision = ['load_rev', 'load_rev_mid']
    provider = ['solar_p2_gap', 'wind_p2_gap']
    uncertainty = ['wind_disagree', 'wind_swing', 'solar_disagree', 'solar_swing']
    variants = {
        'calendar': unconditional,
        'latest': unconditional + level,
        '+renewable revisions': unconditional + level + revision,
        '+renewable provider gaps': unconditional + level + provider,
        '+disagreement and swing': unconditional + level + uncertainty,
        '+all renewable detail': unconditional + level + revision + provider + uncertainty,
        '+load revisions': unconditional + level + load_revision,
        '+renewable and load revisions': unconditional + level + revision + load_revision,
        'calendar and renewable revisions': unconditional + revision,
        'calendar and load revisions': unconditional + load_revision,
        'calendar and all revisions': unconditional + revision + load_revision,
    }
    months = sorted(design.month.unique())
    outputs = {}
    for name, columns in variants.items():
        predictions = []
        for month in months[6:]:
            if month == '2024-04':
                continue
            # D−1 is only partly released at noon. Drop it in full at each month boundary.
            start = pd.Timestamp(month, tz='UTC')
            train = design.index < start - pd.Timedelta(days=1)
            valid = design.month.eq(month)
            model = make_pipeline(StandardScaler(), Ridge(alpha=50))
            model.fit(design.loc[train, columns], design.loc[train, SPREAD])
            predictions.append(pd.Series(model.predict(design.loc[valid, columns]),
                                         index=design.index[valid]))
        pred = pd.concat(predictions)
        actual = design.loc[pred.index, SPREAD]
        stat = pd.DataFrame({
            'mae': (actual - pred).abs(),
            'se': (actual - pred).pow(2),
            'pnl': actual * np.sign(pred),
            'top6': (actual * np.sign(pred)).where(
                pred.abs().groupby(pred.index.floor('D')).rank(method='first', ascending=False) <= 6
            ),
        })
        outputs[name] = stat
    base = outputs['latest']
    weeks = (base.index - base.index.min()).days // 7
    rng = np.random.default_rng(239)
    draw = rng.integers(0, len(np.unique(weeks)), size=(2000, len(np.unique(weeks))))
    counts = base.groupby(weeks).size().to_numpy()[draw].sum(axis=1)
    print('Rolling validation', base.index.min(), base.index.max(), len(base))
    for name, stat in outputs.items():
        daily = stat.groupby(stat.index.floor('D')).pnl.sum()
        lead = (stat.pnl - base.pnl).groupby(weeks).sum().to_numpy()[draw].sum(axis=1) / counts
        month = (stat.pnl - base.pnl).groupby(stat.index.strftime('%Y-%m')).mean()
        print(name, 'MAE', round(stat.mae.mean(), 2), 'RMSE', round(np.sqrt(stat.se.mean()), 2),
              'EUR/hour', round(stat.pnl.mean(), 2), 'EUR/top6 hour', round(stat.top6.mean(), 2),
              'delta vs latest 95% CI', np.round(np.quantile(lead, [.025, .975]), 2),
              'positive months', int((month > 0).sum()), 'daily PnL p10', round(daily.quantile(.1), 2))
        print('   monthly uplift', ' '.join(f'{v:+.2f}' for v in month))
    combined = outputs['+renewable and load revisions'].pnl
    for name in ('+load revisions', 'calendar', 'calendar and all revisions'):
        diff = combined - outputs[name].pnl
        effect = diff.groupby(weeks).sum().to_numpy()[draw].sum(axis=1) / counts
        print('Combined latest+revisions vs', name, round(diff.mean(), 2),
              np.round(np.quantile(effect, [.025, .975]), 2))
    combined = outputs['calendar and all revisions'].pnl
    for name in ('calendar', 'calendar and renewable revisions', 'calendar and load revisions'):
        diff = combined - outputs[name].pnl
        effect = diff.groupby(weeks).sum().to_numpy()[draw].sum(axis=1) / counts
        print('Calendar+all revisions vs', name, round(diff.mean(), 2),
              np.round(np.quantile(effect, [.025, .975]), 2))


def main():
    """Run the study against one extracted organizer history directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, nargs='?')
    args = parser.parse_args()
    manifests = list((Path.home() / '.cache/sfhackathon/history').glob('*/manifest.json'))
    root = args.root if args.root else manifests[0].parent
    p = make_inputs(*load_history(root))
    print('Non-null outcome hours', p[[PRICE, RT, SPREAD]].count().to_dict(),
          'spread identity max delta', (p[RT] - p[PRICE] - p[SPREAD]).abs().max())
    accuracy(p)
    for t in ('solar', 'wind'):
        rows = p[p.light] if t == 'solar' else p
        for signal in ('1', 'err', 'rev', 'rev_mid', 'p2_gap', 'disagree', 'swing'):
            prefix = f'{t}_{signal}'
            outcomes = [f'{t}_err', SPREAD, PRICE, RT]
            if signal in ('disagree', 'swing'):
                outcomes = [f'{t}_abs', 'spread_abs', 'spread_gt30']
            if signal == 'err':
                outcomes = [SPREAD, PRICE, RT]
            print(prefix, *outcomes, contrasts(rows, prefix, outcomes, extra_control='net'))
        for (band, group) in rows.groupby('band', observed=True):
            print(t, band, *[
                (signal, contrasts(group, f'{t}_{signal}', [SPREAD]))
                for signal in ('err', 'rev', 'p2_gap', 'disagree')
            ])
    print('Net surprise', contrasts(p, 'net_err', [SPREAD, PRICE, RT], extra_control='net'))
    print('Thermal surprise', contrasts(p, 'therm_err', [SPREAD], extra_control='net'))
    for label, sample in [('2023 H1', p[p.month < '2023-07']),
                          ('2023 H2', p[(p.month >= '2023-07') & (p.month < '2024-01')]),
                          ('2024 through cutoff', p[p.month >= '2024-01'])]:
        print(label, 'solar revision', contrasts(sample[sample.light], 'solar_rev', [SPREAD], extra_control='net'),
              'wind revision', contrasts(sample, 'wind_rev_mid', [SPREAD], extra_control='net'))
    rolling_comparison(p)


if __name__ == '__main__':
    main()
