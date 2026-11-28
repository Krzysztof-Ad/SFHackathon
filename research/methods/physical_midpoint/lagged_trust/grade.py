"""Grade independently sealed model choices using the organizer's released curves for each book."""
import argparse
import json
import time
import pandas as pd
from observe import DEST, NATIVE, digest
from study import HERE, FULL_V5, samples, report


def run():
    """Require matching original book hashes, earlier-score input and 24 hours of fixed cash."""
    actual = pd.read_parquet(NATIVE / 'scored.parquet')
    thermal = samples()
    daily = thermal.groupby(['day', 'model']).pnl.sum().unstack()
    z = []
    for file in sorted(DEST.glob('2025-??-??.json')):
        r = json.loads(file.read_bytes())
        day = pd.Timestamp(r['day'], tz='UTC')
        sealed = DEST / f"{r['day']}.book.json"
        b = json.loads(sealed.read_bytes())
        path = NATIVE / f"orders-{r['day']}.json"
        gate = NATIVE / f"{r['day']}.json"
        books = json.loads(path.read_bytes())
        index = 'orders' if b['choice'] == 'cap' else 'full_v3'
        if (r['round_id'] != b['round_id'] or digest(sealed)!=r['selected_sha256'] or digest(path)!=b['original_sha256']
            or digest(gate)!=b['receipt_sha256'] or digest(HERE/'design.json')!=b['design_sha256'] or b['orders']!=books[index]
            or pd.Timestamp(r['server_after'])>=pd.Timestamp(r['deadline'])):
            raise ValueError('Gate and chosen orders differ')
        prior = b['cash_differences']
        if list(prior) != [str(d.date()) for d in pd.date_range(day-pd.Timedelta(days=8),periods=5)]:
            raise ValueError('Mismatched prior dates')
        chosen = all(v is not None for v in prior.values()) and sum(prior.values())>0
        if chosen != (b['choice']=='cap'):
            raise ValueError('Sealed choice differs from the fixed rule')
        x = actual[actual.t.dt.normalize().eq(day)].copy()
        if len(x)!=48 or day not in daily.index:
            continue
        group = x.groupby('book')
        if not group.t.nunique().eq(24).all():
            raise ValueError('Unmatched current hours')
        cash=group.pnl.sum();mwh=group.buy.sum()+group.sell.sum()
        native=x[x.book.eq('full_v3')]
        row=dict(day=day,capped=chosen,complete=b['complete'],prior_lift=sum(prior.values()) if b['complete'] else None,spread=(native.settle-native.price).mean())
        for col,book in [('native','full_v3'),('fixed_cap','orders'),('adaptive',index),('inverted','full_v3' if chosen else 'orders')]:
            row[col]=cash[book];row[col+'_mwh']=mwh[book]
        row['uncapped']=daily.at[day,FULL_V5]
        row['uncapped_mwh']=thermal[(thermal.day==day)&(thermal.model==FULL_V5)].mwh.sum()
        z.append(row)
    if z:
        frame=pd.DataFrame(z).set_index('day').sort_index()
        frame.to_csv(DEST/'daily.csv')
        return len(frame)
    return 0


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--watch',action='store_true')
    args=p.parse_args()
    old = -1
    while True:
        n=run()
        if n!=old:
            print("Settled",n,flush=True)
        if n==12 or not args.watch:
            if n:
                report(pd.read_csv(DEST/'daily.csv',index_col='day'))
            break
        old=n
        time.sleep(5)
