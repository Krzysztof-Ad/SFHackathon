"""Seal the book selected by released daily cash before receiving an open-round server receipt."""
from hashlib import sha256
import json
from pathlib import Path
import time
import pandas as pd
from sfhackathon import connect
from sf_hackathon_client import APIError
from study import HERE, V3, FULL_V5, samples, choice

NATIVE = Path.home() / ".local/state/sfhackathon/research/v5-capped-native"
DEST = Path("/private/tmp/sfh-thermal-gate/lagged-trust")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, data):
    temp = path.with_suffix(".part")
    temp.write_text(json.dumps(data, indent=2, default=str, allow_nan=False))
    temp.replace(path)


def run():
    conf = json.loads((HERE / "design.json").read_text())
    reg = json.loads((HERE / "precommit.json").read_text())
    if digest(HERE / "design.json") != reg["design_sha256"]:
        raise ValueError("Changed selection rule")
    DEST.mkdir(exist_ok=True)
    for day in pd.date_range(conf["validation_start"], conf["validation_end_inclusive"], tz="UTC"):
        ds = str(day.date())
        receipt = DEST / f"{ds}.json"
        if receipt.exists():
            continue
        published = NATIVE / f"{ds}.json"
        while not published.exists():
            time.sleep(.3)
        p = json.loads(published.read_bytes())
        original = NATIVE / f"orders-{ds}.json"
        deadline = pd.Timestamp(p["deadline"])
        if p["game_id"] != reg["game_id"] or digest(original) != p["book_sha256"] or pd.Timestamp.now(tz="UTC") >= deadline:
            raise ValueError(f"{ds} source late or changed")
        market = samples()
        label = market.groupby(["day", "model"]).pnl.sum().unstack()
        use, past, complete = choice(day, label)
        prior = {str(t.date()): None if pd.isna(v) else float(v) for t, v in past.items()}
        with connect(timeout=2, max_retries=0) as c:
            s = c.get_game_status()
            if str(s['current_round']['id']) != p['round_id'] or s['current_round']['state'] != 'open' or pd.Timestamp(s['server_time']) < pd.Timestamp(p['server_after_book']):
                raise ValueError("Source round is closed or mismatched")
            books = json.loads(original.read_bytes())
            sealed = DEST / f"{ds}.book.json"
            save(sealed, dict(day=ds, round_id=p['round_id'], cash_differences=prior, complete=complete, choice="cap" if use else "native", original_sha256=digest(original), receipt_sha256=digest(published), design_sha256=reg['design_sha256'], orders=books["orders" if use else "full_v3"], server_before=str(s['server_time'])))
            v = c.get_game_status()
            stamp = pd.Timestamp(v['server_time'])
            if str(v['current_round']['id']) != p['round_id'] or v['current_round']['state']!='open' or stamp>=deadline:
                raise ValueError("Selected book missed the server deadline")
            save(receipt, dict(day=ds, round_id=p['round_id'], selected_sha256=digest(sealed), server_after=str(stamp), deadline=str(deadline), margin=(deadline-stamp).total_seconds()))
            print(ds, use, prior, deadline-stamp, flush=True)


if __name__ == '__main__':
    while True:
        try:
            run()
            break
        except APIError as e:
            if e.status_code not in (None, 409, 429, 502, 503, 504):
                raise
            time.sleep(.3)
