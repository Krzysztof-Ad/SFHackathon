"""Price and compare the one-MW correction to the pinned V3 book."""

import json
from datetime import datetime, timedelta, timezone
from statistics import median

from sf_hackathon_client import Order


def corrected_orders(db, folder, brief, original, recent, game_id, round_id):
    """Freeze the unadjusted V3 book and shift both quotes using released midpoint errors."""
    gate = brief["simulated_gate_at"]
    start = gate - timedelta(days=7)
    marks = dict(db.execute("""
        SELECT delivery_utc, settlement FROM live_market WHERE delivery_utc >= ? AND delivery_utc < ?
          AND voided_by IS NULL AND realised_available = 1 AND settlement IS NOT NULL
    """, (start.isoformat(), gate.isoformat())))
    if (recent["as_of_simulated_at"] != gate or str(recent["as_of_round_id"]) != round_id
            or str(recent["game_id"]) != game_id):
        raise ValueError("Recent settlement snapshot does not match the open gate")
    voided = {str(day["delivery_day"]) for day in recent["days"] if day.get("voided_by")}
    for row in recent["market"]:
        stamp = row["delivery_start"].isoformat()
        marks.pop(stamp, None)
        if (row["realised_available"] and row["settlement_price_eur_mwh"] is not None
                and row["delivery_end"] <= gate):
            marks[stamp] = row["settlement_price_eur_mwh"]

    errors = []
    books = db.execute("""
        SELECT r.round_id,r.payload,t.trial_id FROM rounds r LEFT JOIN trial_rounds t USING(round_id)
        WHERE r.state='accepted' AND substr(json_extract(r.payload,'$.orders[0].delivery_utc'),1,10)
            BETWEEN ? AND ?
    """, (str(start.date()), str(gate.date())))
    for prior_id, payload, trial_id in books:
        if trial_id:
            shadow = folder.parent / trial_id / f"{prior_id}.json"
            if not shadow.exists():
                continue
            orders = json.loads(shadow.read_text())["orders"]
        else:
            orders = json.loads(payload)["orders"]
        bids = {o["delivery_utc"]:o["price_eur_mwh"] for o in orders if o["side"] == "buy"}
        for order in orders:
            stamp = order["delivery_utc"]
            hour = datetime.fromisoformat(stamp)
            if (order["side"] == "sell" and start <= hour < gate and stamp[:10] not in voided
                    and stamp in bids and stamp in marks):
                errors.append(marks[stamp] - (bids[stamp] + order["price_eur_mwh"]) / 2)
    shift = max(-15., min(15., median(errors) / 2)) if len(errors) >= 24 else 0.
    caps = brief["order_constraints"]
    if (len(original) != 48 or caps["max_orders_per_side_per_product"] != 1
            or any(o.volume_mw != 1. for o in original)):
        raise ValueError("Trial requires the complete one-MW single-row V3 book")
    path = folder / f"{round_id}.json"
    evidence = dict(round_id=round_id, gate=gate.isoformat(), shift=shift, observations=len(errors),
                    written_utc=datetime.now(timezone.utc).isoformat(), orders=[o.to_json() for o in original])
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(evidence))
    tmp.replace(path)
    return [Order(o.delivery_utc, o.side, min(caps["price_cap_eur_mwh"],
                  max(caps["price_floor_eur_mwh"], o.price_eur_mwh + shift)), o.volume_mw) for o in original]


def paired_edge(result, shadow):
    """Mark changed products against their full native ladder, allowing the most profitable native tie fill."""
    changed = {row["hour_utc"] for row in shadow["changes"]}
    observed = {}
    advantage = 0.
    for row in result["orders"]:
        stamp = row["delivery_utc"]
        if isinstance(stamp, str):
            stamp = datetime.fromisoformat(stamp)
        if not row["pnl_available"] or stamp.hour not in changed:
            continue
        price, settlement = row["day_ahead_price_eur_mwh"], row["realised_price_eur_mwh"]
        if price is None or settlement is None:
            continue
        observed[stamp] = price, settlement
        advantage += row["pnl_eur"] or 0.
    for row in shadow["full_v3"]:
        stamp = datetime.fromisoformat(row["delivery_utc"])
        if stamp not in observed:
            continue
        price, settlement = observed[stamp]
        sign = 1 if row["side"] == "buy" else -1
        distance = sign * (row["price_eur_mwh"] - price)
        value = sign * row["volume_mw"] * (settlement - price)
        if distance > 0 or (distance == 0 and value > 0):
            advantage -= value
    return advantage
