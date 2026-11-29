"""Observe a sealed 60 MW mixed trial and re-clear full V3 at the same published settlement."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
import time
import pandas as pd
from sfhackathon import connect

ROOT=Path.home()/".local/state/sfhackathon/live"

def digest(data):
    """Return a SHA-256 digest of the given original bytes."""
    return sha256(data).hexdigest()

def curve_file(day,folder,dest,auction):
    """Use an already saved complete organizer curve or fetch the released day once."""
    end=day+pd.Timedelta(days=1)
    path=folder/f"curves-{day.date()}-{end.date()}.parquet"
    if path.exists():return path
    path=dest/path.name
    if path.exists():return path
    with connect(timeout=3,max_retries=0) as client:
        view=client.get_day_ahead_curves(delivery_from=day.date(),delivery_to=end.date())
    if not view["days"][0]["available"]:return None
    frames=[pd.DataFrame({k:v[k] for k in auction.CURVES}).assign(delivery_utc=pd.Timestamp(v["delivery_start"])) for v in view["products"]]
    if len(frames)!=24:return None
    pd.concat(frames).to_parquet(path,index=False)
    return path

def rows_after(start):
    """Return post-start trial audits with a matching accepted payload."""
    with sqlite3.connect((ROOT/"ledger.sqlite3").as_uri()+"?mode=ro",uri=True) as db:
        return db.execute("""select t.trial_id,t.round_id,r.payload,r.evidence,s.complete,s.data from trial_rounds t join rounds r using(round_id)
                            left join results s using(round_id) where r.state='accepted' and substr(json_extract(r.payload,'$.orders[0].delivery_utc'),1,10)>=? order by r.rowid""",(start,)).fetchall()

def grade(record,folder,dest,a):
    """Require matching audit, accepted and settled row multisets and check every official price and fill."""
    trial,rid,raw,evidence,complete,result=record
    target=dest/rid;target.mkdir(exist_ok=True,parents=True)
    path=ROOT/"trials"/trial/f"{rid}.json"
    if not path.exists():return False
    audit=json.loads(path.read_bytes());submitted=json.loads(raw);rec=json.loads(evidence)
    if audit["round_id"]!=rid or str(rec["round_id"])!=rid or pd.Timestamp(audit["captured"])>pd.Timestamp(rec["accepted_at"]):raise ValueError("Mixed audit identity/time does not match")
    actual=a.order_frame(submitted["orders"]);v3=a.order_frame(audit["full_v3"])
    if a.keys(actual)!=a.keys(a.order_frame(audit["orders"])):raise ValueError("Sealed orders differ from accepted payload")
    if not len(actual)==len(v3)==480:raise ValueError("Expected native 60 MW 480-row books")
    if not all(x.groupby(["delivery_utc","side"]).volume_mw.sum().eq(60).all() for x in (actual,v3)):raise ValueError("Unexpected product side MW")
    grid=sorted(actual.delivery_utc.unique())
    day=grid[0].normalize()
    if len(grid)!=24 or not pd.DatetimeIndex(grid).equals(pd.date_range(day,periods=24,freq="h")):raise ValueError("Incomplete UTC grid")
    selected=[h for h in grid if a.keys(actual[actual.delivery_utc.eq(h)])!=a.keys(v3[v3.delivery_utc.eq(h)])]
    scheduled=selected
    if audit["policy"]=="60mw_daylight_midpoint_three":
        cohort=day.date().toordinal()%4
        scheduled=[h for h in grid if 6<=h.hour<=17 and h.hour%4==cohort]
        if len(scheduled)!=3 or not set(selected).issubset(scheduled):raise ValueError("Trial altered hours beyond the frozen rotation")
        if not audit["used"] and selected:raise ValueError("Fallback changed V3")
    provenance={}
    if audit["policy"]=="60mw_v5_no_trail_native_cap5":
        scheduled=list(grid)
        if not audit["used"] and selected:raise ValueError("Fallback changed V3")
        if audit["used"]:
            timestr=str(day.date());source=folder/"v5"/"forward"
            manifest=source/f"{timestr}.json";proof=json.loads(manifest.read_bytes())
            prices=source/f"forecast-{timestr}.parquet"
            if (proof["round_id"]!=rid or digest(prices.read_bytes())!=proof["forecast_sha256"]
                or pd.Timestamp(proof["server_after_book"])>pd.Timestamp(audit["captured"])
                or pd.Timestamp(rec["accepted_at"])>=pd.Timestamp(proof["deadline"])):raise ValueError("Unverified V5 gate evidence")
            fc=pd.read_parquet(prices)
            if not fc.index.equals(pd.DatetimeIndex(grid)):raise ValueError("Different V5 products")
            center=fc.da+(fc.physical_spread/.45).clip(-35,35)
            rebuilt=v3.copy()
            for h in grid:
                sel=rebuilt.delivery_utc.eq(h);orig=v3[sel]
                if not len(orig)==20 or not orig.volume_mw.eq(6).all():raise ValueError("Unexpected native rungs")
                bid=orig[orig.side.eq("buy")].price_eur_mwh.max();ask=orig[orig.side.eq("sell")].price_eur_mwh.min()
                shift=round(max(-5.,min(5.,center.loc[h]-(bid+ask)/2)),4)
                rebuilt.loc[sel,"price_eur_mwh"]=(orig.price_eur_mwh+shift).round(4)
            if a.keys(rebuilt)!=a.keys(actual):raise ValueError("VM shift, price or rung size differs from frozen V5 rule")
            provenance=dict(v5_forecast_sha256=proof["forecast_sha256"],v5_receipt_sha256=digest(manifest.read_bytes()))
    if audit["policy"]=="60mw_evening_original_untrailed_v5":
        scheduled=[t for t in grid if t.hour>=18]
        if not audit["used"] and selected:
            raise ValueError("Evening fallback changed V3")
        if audit["used"]:
            source=folder/"v5"/"forward";ds=str(day.date())
            manifest=source/f"{ds}.json";proof=json.loads(manifest.read_bytes())
            paper=source/f"orders-no-trail-{ds}.parquet"
            if (proof["round_id"]!=rid or digest(paper.read_bytes())!=proof["no_trail_sha256"]
                or audit["forecast"]["physical_orders_sha256"]!=proof["no_trail_sha256"]
                or pd.Timestamp(proof["server_after_book"])>pd.Timestamp(audit["captured"])
                or pd.Timestamp(rec["accepted_at"])>=pd.Timestamp(proof["deadline"])):
                raise ValueError("Unverified evening V5 gate receipt")
            rungs=pd.read_parquet(paper)
            v5orders=[dict(delivery_utc=t,side=side,price_eur_mwh=row[side],volume_mw=row.mw)
                      for (t,_),row in rungs.iterrows() if t.hour>=18 for side in ("buy","sell")]
            expected=pd.concat([v3[v3.delivery_utc.dt.hour<18],a.order_frame(v5orders)],ignore_index=True)
            if len(v5orders)!=120 or a.keys(expected)!=a.keys(actual) or selected!=scheduled:
                raise ValueError("Actual order limits, tapered quantities or eligible evening hours differ")
            provenance=dict(v5_orders_sha256=proof["no_trail_sha256"],v5_receipt_sha256=digest(manifest.read_bytes()))
    info=dict(**provenance,round_id=rid,trial_id=trial,day=str(day.date()),policy=audit["policy"],used=audit["used"],accepted_at=rec["accepted_at"],audit_captured=audit["captured"],
              selected_utc=[h.hour for h in scheduled],changed_utc=[h.hour for h in selected],auction_sha256=digest(Path(a.__file__).read_bytes()),audit_sha256=digest(path.read_bytes()),payload_sha256=digest(raw.encode()),
              incumbent=audit["incumbent_release"],revision=rec["revision"])
    if not (target/"receipt.json").exists():
        (target/"receipt.json").write_text(json.dumps(info,indent=2));print("ACCEPTED",info,flush=True)
    if not complete or not result:return False
    outcome=json.loads(result)
    if not outcome or not outcome["score"]["pnl_complete"]:return False
    if outcome.get("voided_by") or outcome["round_id"]!=rid or outcome["revision"]!=rec["revision"]:raise ValueError("Ineligible official result")
    official=a.order_frame(outcome["orders"])
    if not official.pnl_available.all() or a.keys(official)!=a.keys(actual):raise ValueError("Official and accepted books differ")
    curve=curve_file(day,folder,target,a)
    if curve is None:return False
    levels=pd.read_parquet(curve).groupby("delivery_utc")
    out=[]
    for hour,g in official.groupby("delivery_utc"):
        market=a.normalize_prices(*levels.get_group(hour)[a.CURVES].to_numpy().T)
        book=a.arrays(g);fill=g.groupby("side").filled_mw.sum()
        px=g.day_ahead_price_eur_mwh.iloc[0];st=g.realised_price_eur_mwh.iloc[0]
        residual,fill_error=a.validate_reinsertion(market,book,px,(fill.buy,fill.sell))
        cp,ab,asell=a.fill_bounds(residual,book)
        cash=g.pnl_eur.sum();implied=(fill.buy-fill.sell)*(st-px)
        if abs(implied-cash)>max(.12,.0002*(fill.buy+fill.sell)):raise ValueError("Published fill/P&L mismatch")
        rb=a.arrays(v3[v3.delivery_utc.eq(hour)]);rp,(bl,bu),(sl,su)=a.fill_bounds(residual,rb);spr=st-rp
        ranges=sorted([(bl-su)*spr,(bu-sl)*spr])
        if hour not in selected:
            baseline=cash;bounds=(cash,cash);rfill=fill.buy+fill.sell
        else:
            baseline=(bl-sl)*spr;bounds=ranges;rfill=bl+sl
        out.append(dict(utc=hour,selected=hour in selected,official_cash=cash,v3_cash=baseline,lift=cash-baseline,lower_lift=cash-bounds[1],upper_lift=cash-bounds[0],
                        clearing=px,v3_clearing=rp,settlement=st,actual_buy=fill.buy,actual_sell=fill.sell,v3_buy=bl if hour in selected else fill.buy,
                        v3_sell=sl if hour in selected else fill.sell,actual_fill_error=fill_error,price_error=abs(px-cp),actual_reconstructed=implied,
                        official_fills=fill.buy+fill.sell,v3_fills=rfill))
    z=pd.DataFrame(out);z.to_csv(target/"hourly.csv",index=False)
    if abs(z.official_cash.sum()-outcome["score"]["pnl_eur"])>.02:raise ValueError("Official daily cash mismatch")
    changed_net=(z.actual_buy-z.actual_sell-z.v3_buy+z.v3_sell).abs().sum()
    summary={**info,"changed_net_mwh":float(changed_net),"difference_after_5":float(z.lift.sum()-5*changed_net),
             "difference_after_15":float(z.lift.sum()-15*changed_net),"curve_sha256":digest(curve.read_bytes()),"official_result_sha256":digest(result.encode()),"hours":len(z),
             **z[["official_cash","v3_cash","lift","lower_lift","upper_lift","official_fills","v3_fills"]].sum().to_dict(),
             "max_official_price_error":z.price_error.max(),"max_queue_alternative_fill_mw":z.actual_fill_error.max()}
    (target/"grade.json").write_text(json.dumps(summary,indent=2));print("GRADED",summary,flush=True);print(z[z.selected].round(3).to_string(index=False),flush=True)
    return True

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("auction_source",type=Path);p.add_argument("--start",default="2025-08-26");p.add_argument("--output",type=Path,default=Path("/private/tmp/sfh-60mw-live-grade"));p.add_argument("--curves",type=Path,default=Path("/private/tmp/sfh-thermal-gate"));p.add_argument("--policy");p.add_argument("--watch",action="store_true");args=p.parse_args()
    sys.path.insert(0,str(args.auction_source/"research/methods"))
    import score_wider_phase as auction
    while True:
        completed=False
        for row in rows_after(args.start):
            audit_path=ROOT/"trials"/row[0]/f"{row[1]}.json"
            if args.policy and (not audit_path.exists() or json.loads(audit_path.read_text()).get("policy")!=args.policy):continue
            completed=grade(row,args.curves,args.output,auction) or completed
        if completed or not args.watch:break
        time.sleep(2.5)
