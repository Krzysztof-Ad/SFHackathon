"""Verify the shared-grid auction solver against the independent original per-book curve solver."""
import json
import numpy as np
import pandas as pd
from replay import ARCHIVE,DEST,OFF,a,books,clear_batch

heads=pd.concat([pd.read_parquet(p) for p in sorted(DEST.glob('heads-*.parquet'))])
count=0
maximum=0.
for month in ['2024-01','2024-04','2024-07','2024-10']:
    frame=pd.read_parquet(ARCHIVE/(month+'.parquet'))
    for t,g in frame.groupby('delivery_utc'):
        if t.hour not in [0,6,12,18] or t.day%5:continue
        h=heads.loc[t]
        m=a.normalize_prices(*g[a.CURVES].to_numpy().T)
        group=books((h.center-OFF).round(4),(h.center+OFF).round(4),h.signal)
        p,b,s,bu,su=clear_batch(m,*group)
        for k,book in enumerate(zip(*group)):
            px,(bf,btop),(af,atop)=a.fill_bounds(m,book)
            maximum=max(maximum,np.max(np.abs(np.array([px,bf,af,btop,atop])-np.array([p[k],b[k],s[k],bu[k],su[k]]))))
            count+=1
assert maximum<1e-6
print(json.dumps({'individual_validations':count,'max_difference':maximum}))
