"""Install the per-hour signal-position profile for the 180 MW cap (keeps the 60 MW entry).

Usage: ./run.sh install_hour_block.py C CAP [weight_empirical]
Refits the crowd slope and the observed within-day profile on all released 180 MW-era hours, writes
~/.local/state/sfhackathon/live/ladder.json atomically and appends the profile to ladder-history.jsonl.
"""
import json, sys
from datetime import datetime, timezone
from harness import STATE, WORK
import hour_block as HB

c, cap = float(sys.argv[1]), float(sys.argv[2])
w = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
target = STATE / "live/ladder.json"
profile = json.loads(target.read_text())
profile["180"] = HB.profile_entry(c, cap, weight_empirical=w)
tmp = target.with_suffix(".next"); tmp.write_text(json.dumps(profile)); tmp.replace(target)
with (WORK / "ladder-history.jsonl").open("a") as log:
    log.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "profile": profile}) + "\n")
print("installed hour block: c", c, "cap", cap, "days", profile["180"]["note"]["days"], "targets", profile["180"]["note"]["targets_mw"])
