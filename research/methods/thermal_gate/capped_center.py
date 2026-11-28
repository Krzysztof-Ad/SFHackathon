"""Record the standalone 60 MW capped V5 no-trail translation and its complete native shadow before gate close."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import types

import pandas as pd
from sf_hackathon_client import Order

from connection import connect
from frozen import DATA, REPO
from native_shadow import trial_shadow

NATIVE = (
    Path.home()
    / ".local/state/sfhackathon/research/auction-allocation-20261128/phase3-paper"
)
OUT = Path.home() / ".local/state/sfhackathon/research/v5-capped-native"
RULE = "23617f6415488847c5905e630e545a5cdaf78591"
source = subprocess.check_output(
    ["git", "-C", str(REPO), "show", f"{RULE}:src/physical_probe.py"]
)
policy = types.ModuleType("capped_policy")
exec(compile(source, policy.__name__, "exec"), policy.__dict__)


def capture(client):
    """Persist two complete order books, then confirm the same auction remains open."""
    forecasts = DATA / "v5/forward"
    days = sorted(forecasts.glob("20??-??-??.json"))
    if not days:
        return
    path = days[-1]
    r = json.loads(path.read_text())
    day = r["delivery_day"]
    file = OUT / f"{day}.json"
    deadline = pd.Timestamp(r["deadline"])
    now = pd.Timestamp.now(tz="UTC")
    registration = OUT / "registration.json"
    if not registration.exists():
        first = pd.Timestamp(day) + pd.Timedelta(
            days=int(now >= deadline - pd.Timedelta(seconds=2))
        )
        registration.write_text(
            json.dumps(
                dict(first_day=str(first.date()), source=RULE, created_utc=str(now))
            )
        )
    first = json.loads(registration.read_text())["first_day"]
    for d in pd.date_range(first, pd.Timestamp(day) - pd.Timedelta(days=1)):
        gap = OUT / f"{d.date()}.json"
        if not gap.exists():
            gap.write_text(
                json.dumps(
                    dict(
                        day=str(d.date()),
                        status="gap",
                        reason="No verified pair before deadline",
                    )
                )
            )
    if file.exists() or day < first or now >= deadline - pd.Timedelta(seconds=2):
        return
    native = NATIVE / f"ladders-{day}.json"
    if not native.exists():
        return
    base = json.loads(native.read_text())
    if (
        base["game_id"] != r["game_id"]
        or base["round_id"] != r["round_id"]
        or pd.Timestamp(base["server_verified_at"]) >= deadline
    ):
        raise ValueError("Native baseline differs from forecast round")
    audited_native = trial_shadow(
        r["round_id"], base["incumbent_acceptance"]["accepted_at"], deadline
    )
    original = audited_native or base["full_v3"]
    fit = r["model"]
    model_path = DATA / "v5/fits" / fit["block"] / "model.pkl"
    if hashlib.sha256(model_path.read_bytes()).hexdigest() != fit["model_sha256"]:
        raise ValueError("Fitted bytes differ from registered forecast")
    # The observer continues on newly published fits. Only an immutable release can extend the live allowlist.
    policy.FITS[fit["block"]] = fit["model_sha256"]
    brief = dict(
        products=list(pd.to_datetime(base["delivery"], utc=True).to_pydatetime()),
        order_constraints=r["order_constraints"],
        simulated_gate_at=r["gate"],
    )
    current = dict(
        id=r["round_id"],
        state="open",
        delivery_day=day,
        submission_deadline=r["deadline"],
    )
    context = dict(current_round=current, game=dict(id=r["game_id"]), server_time=now)
    centers, evidence = policy.v5_centers(context, brief, forecasts)
    native_orders = [
        Order(
            pd.Timestamp(o["delivery_utc"]).to_pydatetime(),
            o["side"],
            o["price_eur_mwh"],
            o["volume_mw"],
        )
        for o in original
    ]
    resulting = policy.translated_book(brief, native_orders, centers)
    raw = json.dumps(
        dict(full_v3=original, orders=[o.to_json() for o in resulting]),
        separators=(",", ":"),
    ).encode()
    (OUT / f"orders-{day}.json").write_bytes(raw)
    after = client.get_game_status()
    if (
        str(after["game"]["id"]) != r["game_id"]
        or str(after["current_round"]["id"]) != r["round_id"]
        or after["current_round"]["state"] != "open"
        or pd.Timestamp(after["server_time"]) >= deadline
    ):
        return
    with file.open("x") as out:
        json.dump(
            dict(
                day=day,
                status="captured",
                game_id=r["game_id"],
                round_id=r["round_id"],
                gate=r["gate"],
                deadline=r["deadline"],
                native_source_sha256=hashlib.sha256(native.read_bytes()).hexdigest(),
                book_sha256=hashlib.sha256(raw).hexdigest(),
                server_after_book=str(after["server_time"]),
                policy=policy.POLICY,
                native_reference="trial full_v3" if audited_native else "accepted V3",
                source=RULE,
                forecast=evidence,
            ),
            out,
            indent=2,
        )
    print(day, after["server_time"], flush=True)


if __name__ == "__main__":
    OUT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with connect(timeout=3, max_retries=0) as client:
        while True:
            try:
                capture(client)
            except Exception as e:
                print(type(e).__name__, str(e), flush=True)
            time.sleep(0.6)
