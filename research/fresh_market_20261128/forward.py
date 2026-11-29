"""Record local paper books while the organizer's round is open and score released dates."""
import argparse
import hashlib
import json
import time
from datetime import timedelta

import pandas as pd

from sfhackathon import connect
from sfhackathon.fresh_market_data import LABELS, OUTLOOK, live_panel
from compare import MODELS, RESULTS, SNAPS, order_books, panels, replay
from feeds import capture

FORWARD = RESULTS / "forward"


def record():
    """Save three distinct open-round books with server timestamps bracketing local prediction."""
    FORWARD.mkdir(parents=True, exist_ok=True)
    while len(list(FORWARD.glob("receipt-*.json"))) < 3:
        with connect(max_retries=0) as client:
            status = client.get_game_status()
            rnd = status["current_round"]
            day = rnd["delivery_day"]
            receipt = FORWARD / f"receipt-{day}.json"
            seconds = (rnd["submission_deadline"] - status["server_time"]).total_seconds()
            if receipt.exists() or rnd["state"] != "open" or seconds < 18:
                time.sleep(2 if rnd["state"] != "open" else min(max(seconds + 6, 2), 45))
                continue
            brief = client.get_round_brief(rnd["id"])
            limits = brief["order_constraints"]
            capture("forecasts", str(day), str(day + timedelta(days=1)))
            capture("quotes", str(day), str(day + timedelta(days=1)))
            past = live_panel()
            rows = pd.DataFrame(brief["outlook"])
            rows.index = pd.to_datetime(rows["delivery_utc"],utc=True)
            # The only current-day model inputs are the organizer's open brief and dated feeds.
            raw = pd.concat([past[past.index.normalize() < rows.index[0].normalize()], rows[OUTLOOK]])
            x, y = panels("forward", data=raw)
            books = order_books(x,y,rows.index,str(day))
            for b in books.values():
                for side in ("buy","sell"):
                    b[side+"_limit"] = b[side+"_limit"].clip(limits["price_floor_eur_mwh"], limits["price_cap_eur_mwh"])
            book = pd.concat({m:books[m] for m in MODELS},names=["model","delivery_utc"])
            dest = FORWARD / f"books-{day}.parquet"
            book.to_parquet(dest)
            x.loc[rows.index].to_parquet(FORWARD / f"gate-{day}.parquet")
            after = client.get_game_status()
            if after["current_round"]["id"] != rnd["id"] or after["current_round"]["state"] != "open" or after["server_time"] >= rnd["submission_deadline"]:
                print("Missed prospective deadline",day,flush=True)
                continue
            proof = dict(day=str(day),round_id=str(rnd["id"]),history_revision=status["game"]["history_revision"],
                         gate=str(brief["simulated_gate_at"]),server_start=str(status["server_time"]),
                         server_after_save=str(after["server_time"]),deadline=str(rnd["submission_deadline"]),
                         constraints=limits,book_sha256=hashlib.sha256(dest.read_bytes()).hexdigest())
            receipt.write_text(json.dumps(proof,indent=2))
            print("Recorded",day,after["server_time"],flush=True)


def grade():
    """Wait for released marks and non-voided dates, then score only predeadline books."""
    receipts=[json.loads(p.read_text()) for p in sorted(FORWARD.glob("receipt-*.json"))]
    if len(receipts) != 3:
        raise ValueError("Three distinct prospective receipts required")
    rows=[]
    with connect() as client:
        for r in receipts:
            day=pd.Timestamp(r["day"]).date()
            while True:
                obj=client.get_round_data(delivery_from=day,delivery_to=day+timedelta(days=1))
                di = obj["days"][0]
                if di.get("voided_by"):
                    break
                m=pd.DataFrame(obj["market"])
                if len(m)==24 and m.realised_available.all() and m.settlement_price_eur_mwh.notna().all():
                    break
                time.sleep(25)
            if di.get("voided_by"):
                continue
            m.index=pd.to_datetime(m.delivery_start,utc=True)
            m[["day_ahead_price_eur_mwh","settlement_price_eur_mwh"]].to_parquet(FORWARD/f"marks-{day}.parquet")
            path=FORWARD/f"books-{day}.parquet"
            if hashlib.sha256(path.read_bytes()).hexdigest()!=r["book_sha256"]:
                raise ValueError("Prospective book hash changed")
            books={name:b.droplevel(0) for name,b in pd.read_parquet(path).groupby(level="model")}
            labels=m.rename(columns={"settlement_price_eur_mwh":"realised_price_eur_mwh"})
            capture("curves",str(day),str(day+timedelta(days=1)))
            own=pd.DataFrame(client.get_team_results(r["round_id"])["orders"])
            own["delivery_utc"]=pd.to_datetime(own.delivery_utc,utc=True)
            own=own[["delivery_utc","side","price_eur_mwh","volume_mw","filled_mw","pnl_eur"]]
            own.to_parquet(FORWARD/f"incumbent-{day}.parquet",index=False)
            hourly=replay(books,labels,"live",[SNAPS/f"curves-{day}.parquet"],own)
            if len(hourly.query("model == 'conditional' and cap == 20 and method == 'curves'")) != 24:
                raise ValueError(f"Incomplete forward replay for {day}")
            daily=hourly[hourly.cap==20].assign(mwh=hourly.net_mwh.abs()).groupby(["model","method"])[["mwh","pnl"]].sum().reset_index()
            rows.append(daily.assign(day=str(day)))
    df=pd.concat(rows,ignore_index=True)
    df.to_csv(FORWARD/"daily.csv",index=False)
    print(df.to_string(index=False))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["record","grade"])
    action=parser.parse_args().action
    record() if action=="record" else grade()
