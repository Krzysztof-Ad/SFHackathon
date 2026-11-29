"""Forecast broad rival gains or losses from timestamped official leaderboard releases."""

import argparse
import csv
import json
from collections import Counter
from datetime import date, datetime, timedelta
from math import exp
from pathlib import Path
from statistics import mean

PHASES = ("growth", "mixed", "loss")
DAY = timedelta(days=1)
WARMUP = 30
PRIOR = 6


def read_panel(boards, centers, through):
    """Reduce raw official UTC-noon snapshots to auditable daily counts and opening bounds."""
    raw = [json.loads(p.read_bytes()) for p in sorted(boards.glob("????-??-??.json"))]
    log = boards / "observations.jsonl"
    starts = {}
    if log.exists():
        for line in log.read_text().splitlines():
            rec = json.loads(line)
            raw.append(rec["board"])
            r = rec["status"].get("current_round")
            if r and r.get("starts_at") and r.get("delivery_day"):
                starts[(rec["status"]["game_id"], date.fromisoformat(r["delivery_day"]) - DAY)] = r["starts_at"]

    daily = {}
    games = set()
    for b in raw:
        cutoff = datetime.fromisoformat(b["as_of_simulated_at"])
        d = cutoff.date()
        if d > through or b["frozen_at"]:
            continue
        if cutoff.utcoffset() != timedelta(0) or cutoff.time().isoformat() != "12:00:00":
            raise ValueError("Expected noon UTC cutoff")
        games.add((b["game_id"], b["history_revision"]))
        rivals = {e["team_id"]: e["released_pnl_eur"] for e in b["entries"]
                  if e["team_name"] != "2Good2BeTrue"}
        if len(rivals) != 20 or b["total_teams"] != 21:
            raise ValueError("Expected 20 rivals and our team")
        seen = datetime.fromisoformat(b["server_time"])
        if d in daily and daily[d][1] != rivals:
            raise ValueError(f"Conflicting official standings at {d}")
        if d not in daily or seen < daily[d][0]:
            daily[d] = seen, rivals
    if len(games) != 1:
        raise ValueError("Expected one game and history revision")
    (game, revision), = games

    rows = []
    for d, (observed, teams) in sorted(daily.items()):
        if d - DAY not in daily:
            continue
        previous_seen, previous = daily[d - DAY]
        if teams.keys() != previous.keys():
            raise ValueError("Rival roster changed")
        gains = sum(teams[k] > previous[k] for k in teams)
        losses = sum(teams[k] < previous[k] for k in teams)
        phase = "growth" if gains >= 14 else "loss" if losses >= 14 else "mixed"
        start = starts.get((game, d))
        if not start:
            center = centers / f"centers-{d + DAY}.json"
            if center.exists():
                c = json.loads(center.read_bytes())
                if c["game_id"] != game or datetime.fromisoformat(c["gate"]).date() != d:
                    raise ValueError("Gate seal mismatch")
                # These historical rounds have 30-second slots. Reject a different phase.
                if c["order_constraints"]["max_buy_mw_per_product"] != 60:
                    raise ValueError("Only 30-second, 60 MW slots supported for inferred starts")
                start = (datetime.fromisoformat(c["deadline"]) - timedelta(seconds=30)).isoformat()
        rows.append(dict(noon=d, gains=gains, losses=losses, phase=phase,
                         seen=max(observed, previous_seen).isoformat(), starts_at=start or "",
                         game_id=game, history_revision=revision))
    return rows


def predictions(panel, extra_gate=None, opens_at=None):
    """Fit expanding transition rates using only score receipts observed before each round starts."""
    rows = {date.fromisoformat(r["noon"]): r for r in panel}
    forecasts = []
    openings = {d: datetime.fromisoformat(r["starts_at"]) for d, r in rows.items()
                if r["starts_at"]}
    if extra_gate is not None:
        if opens_at is None or opens_at.utcoffset() is None:
            raise ValueError("Supply a timezone-aware real opening bound")
        openings[extra_gate] = opens_at
    for gate, opening in sorted(openings.items()):
        known = {d: v["phase"] for d, v in rows.items()
                 if d < gate and datetime.fromisoformat(v["seen"]) < opening}
        anchor = gate - DAY
        if anchor not in known:
            continue
        for lag in (1, 2, 3, 4):
            # Lag 1 is the score change ending at gate noon; lags 2–3 overlap delivery.
            pool = [(d, state, known[d + DAY * lag]) for d, state in known.items()
                    if all(d + DAY * j in known for j in range(1, lag + 1))]
            if len(pool) < WARMUP:
                continue
            total = Counter(future for _, _, future in pool)
            base = {s: (total[s] + 1) / (len(pool) + 3) for s in PHASES}
            origin = known[anchor]
            matches = [(d, f) for d, s, f in pool if s == origin]
            counts = Counter(f for _, f in matches)
            prob = {s: (counts[s] + PRIOR * base[s]) / (len(matches) + PRIOR) for s in PHASES}
            target = anchor + DAY * lag
            # Similar three-day rival breadth and target weekends receive greater weight.
            def breadth(d):
                preceding = [d - j * DAY for j in range(3)]
                if any(t not in known for t in preceding):
                    return None
                return mean((int(rows[t]["gains"]) - int(rows[t]["losses"])) / 20
                            for t in preceding)

            recent = breadth(anchor)
            weighted = Counter({s: PRIOR * base[s] for s in PHASES})
            if recent is not None:
                for d, _, f in pool:
                    past = breadth(d)
                    if past is not None:
                        same_weekend = ((d + lag * DAY).weekday() >= 5) == (target.weekday() >= 5)
                        weighted[f] += exp(-abs(recent - past) / .30) * (1.0 if same_weekend else .5)
            total_weight = sum(weighted.values())
            path = [rows.get(anchor + DAY * j, {}).get("phase") for j in range(1, lag + 1)]
            survived = sum(all(known[d + DAY * j] == origin for j in range(1, lag + 1))
                           for d, _ in matches)
            forecasts.append(dict(gate=str(gate), delivery=str(gate + DAY), origin=origin, lag=lag,
                                  target=str(target), truth=rows.get(target, {}).get("phase", ""),
                                  changed_at_origin=known.get(anchor - DAY, origin) != origin,
                                  n_prior=len(pool), n_matched=len(matches), n_survived=survived,
                                  survived=int(all(s == origin for s in path)) if None not in path else "",
                                  **{f"p_{s}": prob[s] for s in PHASES},
                                  **{f"base_{s}": base[s] for s in PHASES},
                                  **{f"breadth_{s}": weighted[s] / total_weight for s in PHASES}))
    return forecasts


def describe(forecasts):
    """Print marginal Brier, accuracy, persistence, run survival and held-out reliability."""
    def score(rows, prefix):
        return mean(sum((r[prefix + s] - (r["truth"] == s)) ** 2 for s in PHASES) for r in rows)

    for lag in range(1, 5):
        group = [r for r in forecasts if r["lag"] == lag and r["truth"]]
        if not group:
            continue
        for name, sample in (("all", group), ("new_origin", [r for r in group if r["changed_at_origin"]])):
            if sample:
                print(lag, name, "n", len(sample), "brier phase/base/breadth",
                      round(score(sample, "p_"), 3), round(score(sample, "base_"), 3), round(score(sample, "breadth_"), 3),
                      "accuracy phase/base/breadth/hold", *[
                          round(mean(max(PHASES, key=lambda s: r[prefix+s]) == r["truth"] for r in sample), 3)
                          for prefix in ("p_", "base_", "breadth_")],
                      round(mean(r["origin"] == r["truth"] for r in sample), 3))
        for state in PHASES:
            g = [r for r in group if r["origin"] == state and r["survived"] != ""]
            if g:
                print(lag, state, "survival", sum(r["survived"] for r in g), len(g),
                      "targets", dict(Counter(r["truth"] for r in g)))
        for state in ("growth", "loss"):
            for lo, hi in ((0, .35), (.35, .50), (.50, .65), (.65, 1.01)):
                g = [r for r in group if lo <= r["p_"+state] < hi]
                if g:
                    print(lag, state, (lo, hi), "n/mean/observed", len(g),
                          round(mean(r["p_"+state] for r in g), 3),
                          round(mean(r["truth"] == state for r in g), 3))


def write_rows(path, rows):
    """Write one CSV header followed by the supplied nonempty list of dictionaries."""
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("panel", type=Path, help="Public daily counts and opening times CSV")
    p.add_argument("--boards", type=Path)
    p.add_argument("--centers", type=Path)
    p.add_argument("--through", type=date.fromisoformat)
    p.add_argument("--forecasts", type=Path)
    p.add_argument("--gate", type=date.fromisoformat, help="Additional simulated gate date with no outcome required")
    p.add_argument("--opens-at", type=datetime.fromisoformat, help="Real UTC scheduled start for the extra gate")
    a = p.parse_args()
    if a.boards:
        if not a.centers or not a.through:
            p.error("--boards requires --centers and --through")
        write_rows(a.panel, read_panel(a.boards, a.centers, a.through))
    with a.panel.open() as f:
        forecasts = predictions(list(csv.DictReader(f)), a.gate, a.opens_at)
    describe(forecasts)
    if a.forecasts:
        write_rows(a.forecasts, forecasts)
    requested = str(a.gate) if a.gate else forecasts[-1]["gate"] if forecasts else None
    for r in forecasts:
        if r["gate"] == requested:
            print("gate forecast", r)
