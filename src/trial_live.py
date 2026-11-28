"""Run a bounded candidate trial and let launchd restore the incumbent automatically."""

import argparse
import fcntl
import json
import math
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import plistlib
import sqlite3
import subprocess
import sys
import time
from uuid import uuid4

from deploy_live import (
    DOMAIN, PLIST, STATE, TRIAL_ENV, bootout_writer, bootstrap, prepare_release,
    release_plist, resolve_release, run, save_plist, switch_service, writer_pid,
)

WATCH_LABEL = "dev.sfhackathon.live.trial"
HEARTBEAT_TIMEOUT = 45


def log(message):
    """Write a UTC-timestamped watchdog event to this trial's log."""
    print(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {message}", flush=True)


def trial_summary(trial_id):
    """Return reserved and terminal counts, released EUR, and the latest round and state."""
    ledger = (STATE / "ledger.sqlite3").as_uri()
    with closing(sqlite3.connect(f"{ledger}?mode=ro", uri=True, timeout=0.2)) as db:
        return db.execute("""
            WITH summary AS (
                SELECT count(*) AS reserved,
                       count(CASE WHEN r.state != 'pending' THEN 1 END) AS terminal,
                       sum(CASE WHEN r.state = 'accepted'
                                 AND json_extract(s.data, '$.voided_by') IS NULL
                                 AND json_extract(s.data, '$.revision') = json_extract(r.evidence, '$.revision')
                                 AND json_type(s.data, '$.score.released_pnl_eur') IN ('integer', 'real')
                                THEN json_extract(s.data, '$.score.released_pnl_eur') END) AS pnl,
                       max(t.rowid) AS latest
                FROM trial_rounds t LEFT JOIN rounds r USING (round_id)
                LEFT JOIN results s USING (round_id)
                WHERE t.trial_id=?
            )
            SELECT reserved, terminal, coalesce(pnl, 0), t.round_id, r.state
            FROM summary LEFT JOIN trial_rounds t ON t.rowid=latest
            LEFT JOIN rounds r ON r.round_id=t.round_id
        """, (trial_id,)).fetchone()


def relative_stop(trial):
    """Check released team fills against the frozen equal-size V3 book on the same hours."""
    from sfhackathon.trial_calibration import paired_edge

    uri = (STATE / "ledger.sqlite3").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=0.2)) as db:
        rows = db.execute("""SELECT t.round_id,s.data FROM trial_rounds t JOIN results s USING(round_id)
            JOIN rounds r USING(round_id) WHERE t.trial_id=? AND r.state='accepted'
            AND json_extract(s.data,'$.voided_by') IS NULL
            AND json_extract(s.data,'$.revision')=json_extract(r.evidence,'$.revision')""", (trial.name,))
        edge = sum(paired_edge(json.loads(raw), json.loads((trial / f"{rid}.json").read_text()))
                   for rid, raw in rows)
    return f"Candidate trails equal-size V3 by {-edge:.2f} EUR" if edge <= -150 else None


def stop_reason(reserved, terminal, released_pnl, max_rounds, loss_limit):
    """Return the fallback reason when released losses or the round budget reach their limit."""
    if released_pnl <= -loss_limit:
        return f"Trial released P&L reached EUR {released_pnl:,.2f}"
    if reserved >= max_rounds and terminal == reserved:
        return "Trial round budget reached"
    return None


def restore(incumbent, candidate):
    """Reload the saved incumbent plist while holding the deployment lock."""
    bootout_writer(missing_ok=True)
    save_plist(incumbent)
    try:
        bootstrap()
    except Exception:
        # Keep the trial token so launchd can retry the watchdog against the same owner.
        save_plist(candidate)
        raise


def watch(trial):
    """Observe only the matching candidate and restore its incumbent on a stop condition."""
    incumbent = (trial / "incumbent.plist").read_bytes()
    config = trial / "candidate.plist"
    candidate = config.read_bytes()
    service = plistlib.loads(candidate)
    env = service["EnvironmentVariables"]
    expires = int(env["SF_HACKATHON_TRIAL_EXPIRES_AT"])
    max_rounds = int(env["SF_HACKATHON_TRIAL_MAX_ROUNDS"])
    loss_limit = float(env["SF_HACKATHON_TRIAL_LOSS_EUR"])
    python = Path(service["WorkingDirectory"]) / ".venv/bin/python"
    heartbeat = trial / "heartbeat"
    stop = trial / "stop"
    last_probe = float("-inf")
    latest = None
    (trial / "watchdog.ready").touch()

    with (STATE / "deploy.lock").open("a") as lock:
        while True:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                if PLIST.read_bytes() != candidate:
                    log("Trial no longer owns the active service")
                    return
                if stop.exists():
                    reason = stop.read_text().strip() or "Candidate requested fallback"
                elif time.time() >= expires:
                    reason = "Trial wall-clock limit reached"
                else:
                    reason = None
                if not reason and time.monotonic() - last_probe >= 5:
                    last_probe = time.monotonic()
                    last_heartbeat = heartbeat.stat().st_mtime if heartbeat.exists() else config.stat().st_mtime
                    if time.time() - last_heartbeat > HEARTBEAT_TIMEOUT or not writer_pid(python):
                        reason = "Candidate writer became unhealthy"
                try:
                    reserved, terminal, released_pnl, round_id, state = trial_summary(trial.name)
                    reason = reason or stop_reason(reserved, terminal, released_pnl, max_rounds, loss_limit) or relative_stop(trial)
                    if round_id and (round_id, state) != latest:
                        log(f"Trial round {round_id} {state or 'reserved'}")
                        latest = (round_id, state)
                except (sqlite3.Error, ValueError, TypeError, OSError, KeyError) as error:
                    if "locked" not in str(error) and (
                        "no such table" not in str(error) or heartbeat.exists()
                    ):
                        reason = reason or "Candidate trial ledger could not be read"
                if reason:
                    stop.write_text(reason + "\n")
                    log(reason)
                    restore(incumbent, candidate)
                    release = Path(plistlib.loads(incumbent)["WorkingDirectory"]).name
                    log(f"Restored incumbent {release}")
                    return
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)
            time.sleep(0.5)


def load_watchdog(trial, release):
    """Start the detached launch agent from the immutable release, restarting it after failures."""
    target = f"{DOMAIN}/{WATCH_LABEL}"
    if subprocess.run(["launchctl", "print", target], capture_output=True).returncode == 0:
        run("launchctl", "bootout", target)
    agent = trial / "watchdog.plist"
    log_path = str(trial / "watchdog.log")
    agent.write_bytes(plistlib.dumps({
        "Label": WATCH_LABEL,
        "ProgramArguments": [str(release / ".venv/bin/python"), "-E", "-s", "-u",
                             str(release / "src/trial_live.py"), "--watch", str(trial)],
        "WorkingDirectory": str(release),
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
        "ThrottleInterval": 2,
        "StandardOutPath": log_path,
        "StandardErrorPath": log_path,
    }))
    run("launchctl", "bootstrap", DOMAIN, str(agent))
    deadline = time.monotonic() + 5
    while not (trial / "watchdog.ready").exists():
        if time.monotonic() >= deadline:
            raise RuntimeError("The trial watchdog did not start. The incumbent is still running.")
        time.sleep(0.1)


def start(args):
    """Stage the reviewed candidate and start a trial only from the expected full incumbent SHA."""
    with (STATE / "deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        incumbent = PLIST.read_bytes()
        service = plistlib.loads(incumbent)
        incumbent_release = Path(service["WorkingDirectory"])
        if incumbent_release != STATE / "releases" / args.incumbent:
            raise SystemExit(f"Incumbent changed. Current release is {incumbent_release.name}.")
        if any(name in service.get("EnvironmentVariables", {}) for name in TRIAL_ENV):
            raise SystemExit("The writer is already configured for a trial.")
        release = resolve_release(args.commit)
        if release == incumbent_release:
            raise SystemExit("Choose a candidate commit different from the incumbent.")
        prepare_release(release)
        python = release / ".venv/bin/python"
        run(str(python), "-I", "-c", "import sys; from sfhackathon.live import TRIAL_WIRE_VERSION; "
            "sys.exit(0 if TRIAL_WIRE_VERSION == 1 else 'Incompatible trial writer')", cwd=release)
        if not (release / "src/trial_live.py").is_file():
            raise SystemExit("The committed candidate is missing its watchdog script.")
        if not writer_pid(incumbent_release / ".venv/bin/python"):
            raise SystemExit("The expected incumbent writer is not running.")

        trial = STATE / "trials" / str(uuid4())
        trial.mkdir(parents=True, mode=0o700)
        expires = int(time.time()) + args.minutes * 60
        candidate = release_plist(incumbent, release, {
            "SF_HACKATHON_TRIAL_ID": trial.name,
            "SF_HACKATHON_TRIAL_MAX_ROUNDS": str(args.rounds),
            "SF_HACKATHON_TRIAL_EXPIRES_AT": str(expires),
            "SF_HACKATHON_TRIAL_LOSS_EUR": str(args.loss_eur),
        })
        (trial / "incumbent.plist").write_bytes(incumbent)
        (trial / "candidate.plist").write_bytes(candidate)
        load_watchdog(trial, release)
        switch_service(incumbent, candidate)
        log(f"Started candidate {release.name} with at most {args.rounds} rounds or {args.minutes} minutes")
        print(f"Watchdog log {trial / 'watchdog.log'}")


def main():
    """Run the operator command or the private launchd watchdog entry point."""
    if len(sys.argv) == 3 and sys.argv[1] == "--watch":
        watch(Path(sys.argv[2]))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit", help="Reviewed candidate commit SHA or tag")
    parser.add_argument("--incumbent", required=True, help="Expected full SHA of the currently pinned release")
    parser.add_argument("--rounds", default=2, type=int, help="Maximum distinct attempted rounds (default 2)")
    parser.add_argument("--minutes", default=4, type=int, help="Maximum wall-clock minutes (default 4)")
    parser.add_argument("--loss-eur", default=250.0, type=float, help="Early fallback after this released loss (default 250)")
    args = parser.parse_args()
    if len(args.incumbent) != 40 or any(char not in "0123456789abcdef" for char in args.incumbent):
        parser.error("--incumbent requires a full lowercase commit SHA")
    if args.rounds < 1 or args.minutes < 1 or not math.isfinite(args.loss_eur) or args.loss_eur <= 0:
        parser.error("--rounds, --minutes and --loss-eur must be positive")
    start(args)


if __name__ == "__main__":
    main()
