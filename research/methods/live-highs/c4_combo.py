"""c4 combos around the hour-block interactions."""
import numpy as np, pandas as pd
from c4_features import B, F, run, wf, gi, corr
res = {}
Xb = pd.concat([B, F["blocks"]], axis=1)
res["blk_c250"] = run("blocks clip250", Xb, clipv=250)
res["blk_a200"] = run("blocks alpha200", Xb, alpha=200)
res["blk_a60"] = run("blocks alpha60", Xb, alpha=60)
res["blk_gap1"] = run("blocks gap1", Xb, gap=1)
res["blk_hl365"] = run("blocks hl365", Xb, hl=365)
h = F["harm"][["sin1", "cos1"]]
res["blk_harm2"] = run("blocks + sin/cos only", pd.concat([Xb, h], axis=1))
res["blk_harm"] = run("blocks + harm", pd.concat([Xb, F["harm"]], axis=1))
res["blk_rel"] = run("blocks + rel", pd.concat([Xb, F["rel"]], axis=1))
pd.to_pickle({k: v[1] for k, v in res.items()}, "c4_res_combo.pkl")
pd.to_pickle({k: v[0] for k, v in res.items()}, "c4_s_combo.pkl")
