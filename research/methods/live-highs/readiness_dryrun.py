"""Offline dry run of pinned release build_ladder_orders at 180 MW and odd caps. No API."""
import numpy as np, pandas as pd, math, time
from collections import defaultdict
from sfhackathon import strategy as S
prods=[pd.Timestamp("2026-11-30",tz="UTC")+pd.Timedelta(hours=h) for h in range(24)]
rng=np.random.default_rng(0); fair=rng.uniform(-20,300,24)
def brief(cap,rows=10,fl=-500,ce=1200,prods=prods):
    return {"products":prods,"order_constraints":{"price_floor_eur_mwh":fl,"price_cap_eur_mwh":ce,
        "max_buy_mw_per_product":cap,"max_sell_mw_per_product":cap,"max_orders_per_side_per_product":rows}}
for cap in (60,180,180.0005,179.9995,180.0001,181.234567,0.0099):
    t=time.perf_counter(); o=S.build_ladder_orders(brief(cap),fair); dt=time.perf_counter()-t
    kw=defaultdict(int); rws=defaultdict(int)
    for x in o: kw[(x.delivery_utc,x.side)]+=round(x.volume_mw*1000); rws[(x.delivery_utc,x.side)]+=1
    ok=all(abs(x.volume_mw*1000-round(x.volume_mw*1000))<1e-6 and -500<=x.price_eur_mwh<=1200 and x.price_eur_mwh==round(x.price_eur_mwh,4) for x in o)
    print(cap,len(o),sorted(set(x.volume_mw for x in o))[:3],"maxkw",max(kw.values()),"cap_kw",math.floor(cap*1000+1e-9),"maxrows",max(rws.values()),"ok",ok,f"{dt*1000:.1f}ms")
# extreme fair: bounds clamp
o=S.build_ladder_orders(brief(180),np.array([-480]*12+[1190]*12,float)); print("extreme",len(o),min(x.price_eur_mwh for x in o),max(x.price_eur_mwh for x in o))
# NaN fair, rows=5, rows=20
print(len(S.build_ladder_orders(brief(180),np.r_[np.nan,fair[1:]])), len(S.build_ladder_orders(brief(180,5),fair)), len(S.build_ladder_orders(brief(180,20),fair)))
# payload size
import json; o=S.build_ladder_orders(brief(180),fair); print(len(json.dumps([x.__dict__ if hasattr(x,'__dict__') else str(x) for x in o])))
