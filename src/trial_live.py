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


def trial_rounds(trial_id):
    """Read reserved candidate rounds, receipts, and cached official team results without API calls."""
    ledger = (STATE / "ledger.sqlite3").as_uri()
    with closing(sqlite3.connect(f"{ledger}?mode=ro", uri=True, timeout=0.2)) as db:
        return db.execute("""
            SELECT t.round_id, r.state, r.evidence, s.data
            FROM trial_rounds t LEFT JOIN rounds r USING (round_id)
            LEFT JOIN results s USING (round_id)
            WHERE t.trial_id=? ORDER BY t.rowid
        """, (trial_id,)).fetchall()


def stop_reason(rows, max_rounds, loss_limit):
    """Return the fallback reason when released losses or the round budget reach their limit."""
    released = []
    for _, state, receipt_json, result_json in rows:
        if state != "accepted" or not receipt_json or not result_json:
            continue
        receipt = json.loads(receipt_json)
        result = json.loads(result_json) or {}
        if result.get("voided_by") or result.get("revision") != receipt.get("revision"):
            continue
        pnl = (result.get("score") or {}).get("released_pnl_eur")
        if pnl is not None:
            released.append(float(pnl))
    total = math.fsum(released)
    if total <= -loss_limit:
        return f"Trial released P&L reached EUR {total:,.2f}"
    if len(rows) >= max_rounds and all(state not in (None, "pending") for _, state, *_ in rows):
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
    seen = set()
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
                    rows = trial_rounds(trial.name)
                    reason = reason or stop_reason(rows, max_rounds, loss_limit)
                except (sqlite3.Error, ValueError, TypeError) as error:
                    if "locked" not in str(error) and (
                        "no such table" not in str(error) or heartbeat.exists()
                    ):
                        reason = reason or "Candidate trial ledger could not be read"
                    rows = []
                for round_id, state, *_ in rows:
                    if (round_id, state) not in seen:
                        log(f"Trial round {round_id} {state or 'reserved'}")
                        seen.add((round_id, state))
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
