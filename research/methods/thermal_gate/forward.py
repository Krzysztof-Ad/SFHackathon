"""Capture one-row paper books and later-phase price centers while each auction is open."""

import time, hashlib, json
import pandas as pd
import numpy as np
from threadpoolctl import threadpool_limits
from candidate import ROOT, DAY, HOUR, gates, prompt, predict, v
from frozen import MODELS, load_model
from physical import phys_forecast
from connection import connect
from switch import choose


def capture(c, model, physmodel):
    """Write an open-round paper snapshot after validating its gate, limits and remaining time."""
    status = c.get_game_status()
    r = status["current_round"]
    day = pd.Timestamp(r["delivery_day"], tz="UTC")
    gate = day - 12 * HOUR
    rows = r["order_limits"]["max_orders_per_side_per_product"]
    if rows not in (1, 10):
        return 2
    directory = ROOT if rows == 1 else ROOT / "multirow"
    directory.mkdir(exist_ok=True, mode=0o700)
    prefix = "forward" if rows == 1 else "centers"
    dst = directory / f"{prefix}-{day.date()}.parquet"
    wait = (r["submission_deadline"] - status["server_time"]).total_seconds()
    if r["state"] != "open":
        return 2
    if wait < 10 or dst.with_suffix(".json").exists():
        return min(55, max(2, wait + 4.5))
    h, q = gates()
    time.sleep(0.6)
    brief = c.get_round_brief(r["id"])
    assert (
        pd.Timestamp(brief["simulated_gate_at"]) == gate
        and str(brief.get("round_id", r["id"])) == r["id"]
    )
    bound = dict(delivery_from=day.date(), delivery_to=(day + DAY).date())
    time.sleep(0.6)
    quotes = c.get_commodity_quotes(**bound)
    time.sleep(0.6)
    fc = c.get_forecasts(**bound)
    time.sleep(0.6)
    rd = c.get_round_data(delivery_from=(day - 2 * DAY).date(), delivery_to=day.date())
    for o in (quotes, fc, rd):
        assert pd.Timestamp(o["as_of_simulated_at"]) == gate, (
            o.get("as_of_simulated_at"),
            gate,
        )
    recv = prompt(pd.DataFrame(quotes["rows"]))
    assert recv.loc[day, list(v.COMMODITIES)].notna().all()
    pd.DataFrame(quotes["rows"]).to_parquet(
        ROOT / f"quotes-gate-{day.date()}.parquet", index=False
    )
    q.loc[day, list(v.COMMODITIES)] = recv.loc[day, list(v.COMMODITIES)]
    # Refresh realized labels/physicals and DA anchors from gate-bounded released data.
    prev = pd.DataFrame(rd["outlook"]).set_index("delivery_start")
    prev.index = pd.to_datetime(prev.index, utc=True)
    market = pd.DataFrame(rd["market"]).set_index("delivery_start")
    fund = pd.DataFrame(rd["realised_fundamentals"]).set_index("delivery_start")
    prev[v.CLEAR] = market.day_ahead_price_eur_mwh
    prev[v.SETTLE] = market.settlement_price_eur_mwh.where(market.realised_available)
    for col in ("demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"):
        prev[col] = fund[col]
    for col in v.COMMODITIES:
        prev[col] = q[col].reindex(prev.index.normalize()).to_numpy()
    prev = prev.combine_first(h.reindex(prev.index))
    current = v.indexed(pd.DataFrame(brief["outlook"]))
    current = v.attach_revisions(current, v.compute_revisions_from_rows(fc["rows"]))
    for k in v.COMMODITIES:
        current[k] = q[k].loc[day]
    h = pd.concat([h[h.index < prev.index.min()], prev, current])
    caps = brief["order_constraints"]
    mw = caps["max_buy_mw_per_product"]
    if (
        caps["max_sell_mw_per_product"] != mw
        or caps["max_orders_per_side_per_product"] != rows
        or (rows, mw) not in ((1, 20), (10, 60), (10, 180))
    ):
        raise ValueError("Unsupported size/row constraints in active brief")
    out = predict(h, q, current.index, model, caps)
    ctx = h[(h.index >= day - 45 * DAY) & (h.index < day)].copy()
    ctx.loc[
        ctx.index >= gate,
        [v.SETTLE, "demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"],
    ] = np.nan
    blend, physical, _ = phys_forecast(current, ctx, physmodel)
    out["sp2"] = blend
    out["sp2physical"] = physical
    half = 0.5 * (out.sell_limit - out.buy_limit)
    center = out.da + np.clip(2 * blend, -35, 35)
    out["phys_buy"] = (
        (center - half)
        .clip(caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"])
        .round(4)
    )
    out["phys_sell"] = (
        (center + half)
        .clip(caps["price_floor_eur_mwh"], caps["price_cap_eur_mwh"])
        .round(4)
    )
    assert len(out) == 24 and out.buy_limit.lt(out.sell_limit).all()
    policy, delta = choose(out)
    if rows == 10:
        out["center"] = center
        out["util"] = v.build_feature_matrices(current, ctx)[1]["util"].to_numpy()
        released = ctx.loc[(ctx.index >= gate - DAY) & (ctx.index < gate)]
        out["trail_hours"] = int(
            np.isfinite(released[v.SETTLE] - released[v.CLEAR]).sum()
        )
        out = out[
            [
                "da",
                "sp2",
                "sp2physical",
                "center",
                "util",
                "trail",
                "trail_hours",
                "sp4",
            ]
        ]

    # Sibling paper refits reuse these exact pre-clearing inputs without extra feed requests.
    comparison = ROOT / "gate-inputs"
    comparison.mkdir(mode=0o700, exist_ok=True)
    gate_frame = (
        h.loc[h.index >= day - 45 * DAY].select_dtypes(include=["number"]).copy()
    )
    gate_frame.loc[
        gate_frame.index >= gate,
        [v.SETTLE, "demand_mw", "wind_mw", "solar_mw", "thermal_available_mw"],
    ] = np.nan
    gate_frame.loc[gate_frame.index >= day, v.CLEAR] = np.nan
    gate_frame.to_parquet(comparison / f"hourly-{day.date()}.parquet")
    q.loc[(q.index >= day - 20 * DAY) & (q.index <= day)].to_parquet(
        comparison / f"prompt-{day.date()}.parquet"
    )
    pending = directory / f"{prefix}-pending.parquet"
    out.to_parquet(pending)
    after = c.get_game_status()
    if (
        after["current_round"]["id"] != r["id"]
        or after["current_round"]["state"] != "open"
        or after["server_time"] >= r["submission_deadline"]
    ):
        pending.unlink()
        return 2
    pending.rename(dst)
    proof = dict(
        game_id=str(status["game"]["id"]),
        round_id=r["id"],
        delivery_day=str(day.date()),
        gate=str(gate),
        server_start=str(status["server_time"]),
        server_after_book=str(after["server_time"]),
        deadline=str(r["submission_deadline"]),
        price_sha256=hashlib.sha256(dst.read_bytes()).hexdigest(),
        model_sha256=hashlib.sha256((MODELS / "model.pkl").read_bytes()).hexdigest(),
        phys_sha256=hashlib.sha256((MODELS / "physical.pkl").read_bytes()).hexdigest(),
        volume_per_side=mw if rows == 1 else None,
        kind="one_row_book" if rows == 1 else "price_centers",
        clearing_switch_choice=policy if rows == 1 else None,
        median_abs_da_adjustment=delta,
        order_constraints=caps,
        quote_trade_dates={
            str(k): str(val)
            for k, val in pd.DataFrame(quotes["rows"])
            .query("trade_date<=@gate")
            .groupby("commodity")
            .trade_date.max()
            .items()
        },
        trail_hours=int(out.trail_hours.iloc[0]),
    )
    receipt = dst.with_suffix(".json")
    temporary_receipt = receipt.with_suffix(".pending")
    temporary_receipt.write_text(json.dumps(proof, indent=2))
    temporary_receipt.replace(receipt)
    print("predeadline", day.date(), proof["server_after_book"], flush=True)
    return max(
        2,
        min(
            55, (r["submission_deadline"] - after["server_time"]).total_seconds() + 4.5
        ),
    )


if __name__ == "__main__":
    model = load_model("model.pkl")
    physmodel = load_model("physical.pkl")
    with connect(timeout=4, max_retries=0) as client, threadpool_limits(limits=1):
        while True:
            try:
                delay = capture(client, model, physmodel)
            except Exception:
                import traceback

                traceback.print_exc()
                delay = 4
            time.sleep(delay)
