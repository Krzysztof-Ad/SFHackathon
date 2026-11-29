"""Describe gate signal calibration, source coverage and complete matched public release windows."""
import argparse
from pathlib import Path
import json

import pandas as pd

from books import DATA, DB, OUT, SRC, original, sha
from grade import curve

NAMES = ['2Good2BeTrue', 'aLLMighty aLLMonds', 'gex', 'Els Quantre Fantàstics', 'Gaians']
BOARD = Path('/private/tmp/sfh-top3-board')


def calibration(h, dest):
    """Count successful sign calls and conditional realised spreads on exactly the same hours."""
    base = h[h.book.eq('native')].set_index('t').copy()
    components = []
    for f in sorted((DATA / 'premium25/historical').glob('*.parquet')):
        x = pd.read_parquet(f)
        if not x.empty and x.max_center_error.max() <= .000051:
            components.append(x.native_spread)
    if components:
        base['native_spread'] = pd.concat(components).reindex(base.index)
    else:
        base['native_spread'] = float('nan')
    rows = []
    for side, sign in [('short', -1), ('long', 1)]:
        extreme = base.physical * sign > 15
        peer = base.estimated_peer_net * sign >= 15
        valid = base.native_spread.notna()
        cases = {
            'all signed V5 forecasts': base.physical * sign > 0,
            'V5 extreme, native already positioned': extreme & ~base[side],
            'V5 extreme, native weak': extreme & base[side],
            'fitted public median extreme': peer,
            'V5 and fitted public median both extreme': extreme & peer,
            'overlap V5 directional': valid & (base.physical * sign > 0),
            'overlap V3 directional': valid & (base.native_spread * sign > 0),
            'overlap V5 extreme': valid & extreme,
            'overlap V3 extreme': valid & (base.native_spread * sign > 15),
            'overlap V5 extreme, V3 sign opposes': valid & extreme & (base.native_spread * sign < 0),
            'overlap V5 extreme, V3 sign agrees': valid & extreme & (base.native_spread * sign > 0),
        }
        for label, chosen in cases.items():
            b = base[chosen]
            rows.append(dict(side=side, subset=label, days=b.day.nunique(), hours=len(b),
                             sign_hit=(b.spread * sign > 0).mean(), realised_spread=b.spread.mean(),
                             mean_native_gate_mw=b.expected_native_net.mean()))
    pd.DataFrame(rows).to_csv(dest / 'calibration.csv', index=False)


def peers(h, dest):
    """Compare matched books with public cumulative-score differences and reconcile own cash."""
    cash = h.pivot(index='t', columns='book', values='fb')
    actual = h.drop_duplicates('t').set_index('t').actual
    snapshots = {}
    for f in sorted(BOARD.glob('20??-??-??.json')):
        j = json.loads(f.read_bytes())
        prices = {e['team_name']: e['released_pnl_eur'] for e in j['entries']}
        prices['third'] = next(e['released_pnl_eur'] for e in j['entries'] if e['rank'] == 3)
        snapshots[pd.Timestamp(j['as_of_simulated_at'])] = prices
    rows = []
    for end, last in sorted(snapshots.items()):
        start = end - pd.Timedelta(days=1)
        index = pd.date_range(start, periods=24, freq='h')
        if start not in snapshots or not index.isin(cash.index).all():
            continue
        b = {k: last[k] - snapshots[start][k] for k in NAMES + ['third']
             if k in last and k in snapshots[start]}
        assert abs(actual.loc[index].sum() - b['2Good2BeTrue']) < .2
        rows.append(dict(end=end, **{'public_' + k: v for k, v in b.items()}, **cash.loc[index].sum().to_dict()))
    pd.DataFrame(rows).to_csv(dest / 'peer-windows.csv', index=False)


def coverage(first, last, present, dest):
    """Record digest of source gate receipt, forecast, original native book and curve on each graded day."""
    rows = []
    for t in pd.date_range(first, last):
        day = str(t.date())
        receipt = SRC / (day + '.json')
        r = dict(day=day, graded=day in present)
        if receipt.exists():
            j = json.loads(receipt.read_bytes())
            assert pd.Timestamp(j['server_after_book']) < pd.Timestamp(j['deadline'])
            r.update(v5_sha=sha(receipt), forecast_sha=j['forecast_sha256'],
                     full_v5_sha=j['no_trail_sha256'], frozen_at=j['server_after_book'], deadline=j['deadline'])
            try:
                _, r['native_sha'], r['native_type'] = original(day, j)
            except FileNotFoundError:
                r['missing'] = 'native source absent'
            c = curve(day, False)
            if c is not None:
                r['curve_sha'] = sha(c)
            else:
                r['missing'] = 'curve absent from grading cache'
        else:
            r['missing'] = 'original V5 receipt absent'
        if not r['graded'] and not r.get('missing'):
            r['missing'] = 'complete accepted result or prospective receipt absent'
        rows.append(r)
    pd.DataFrame(rows).to_csv(dest / 'coverage.csv', index=False)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('dest', type=Path)
    ap.add_argument('first')
    ap.add_argument('last')
    args = ap.parse_args()
    h = pd.read_parquet(args.dest / 'hourly.parquet')
    calibration(h, args.dest)
    peers(h, args.dest)
    coverage(args.first, args.last, set(h.day), args.dest)
