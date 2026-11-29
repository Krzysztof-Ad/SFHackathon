"""Recombine exact independent product clearings under the requested four-hour Prague morning."""
from pathlib import Path

import pandas as pd

import evaluate


if __name__ == '__main__':
    parent=evaluate.OUT
    h=pd.read_parquet(parent/'hourly.parquet')
    local=h.t.dt.tz_convert('Europe/Prague').dt.hour
    outside=local.eq(10)
    native=h[h.policy.eq('native')].set_index('t')
    for field in ['net','buys','sells','cash','fb1','fb2','queue']:
        h.loc[outside,field]=h.loc[outside,'t'].map(native[field]).to_numpy()
    h.loc[outside,['morning','scarce']]=False
    h.loc[outside,['p90','residual']]=float('nan')
    evaluate.OUT=parent/'four-hours'
    evaluate.OUT.mkdir(exist_ok=True)
    evaluate.summary(h)
