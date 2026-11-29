import pandas as pd
from pathlib import Path
H=Path.home()/".cache/sfhackathon/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f"
for d in ["prices_hourly","outlook_hourly"]:
    x=pd.read_parquet(H/d/"2024-06.parquet"); print(d, x.shape); print(x.dtypes.to_string()); print(x.head(2).T.to_string())
for d in ["base_truth_15m"]:
    x=pd.read_parquet(sorted((H/d).glob("*.parquet"))[0]); print(d, x.shape); print(x.dtypes.to_string())
from harness import load
_,_,m=load(); print(m.columns.tolist()); print(m.index.min(), m.index.max(), len(m))
