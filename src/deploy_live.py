"""Promote one committed release to the trading Mac's existing launchd service."""

import argparse
import fcntl
import os
import plistlib
from pathlib import Path
import subprocess
import time

STATE = Path.home() / ".local/state/sfhackathon/live"
LABEL = "dev.sfhackathon.live"
DOMAIN = f"gui/{os.getuid()}"
PLIST = STATE / f"{LABEL}.plist"


def run(*args, **kwargs):
    """Run a deployment command and stop on any nonzero exit."""
    return subprocess.run(args, check=True, text=True, **kwargs)


def save_plist(data):
    """Atomically replace the service definition, including the original game pin and log paths."""
    temporary = PLIST.with_suffix(".next")
    temporary.write_bytes(data)
    temporary.replace(PLIST)


def bootstrap():
    """Load the service once launchd finishes removing the previous job with this label."""
    for _ in range(20):
        attempt = subprocess.run(["launchctl", "bootstrap", DOMAIN, str(PLIST)],
                                 text=True, capture_output=True)
        if attempt.returncode == 0:
            return
        if attempt.returncode != 5:
            break
        time.sleep(0.5)
    raise RuntimeError(attempt.stderr.strip() or "launchd bootstrap failed")


def wait_for_writer(python, timeout=20):
    """Wait until launchd's new process owns the trading lock and runs the selected interpreter."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        service = subprocess.run(["launchctl", "print", f"{DOMAIN}/{LABEL}"], capture_output=True, text=True)
        pid = next((line.split()[-1] for line in service.stdout.splitlines()
                    if line.strip().startswith("pid = ")), None)
        if pid:
            cmd = subprocess.run(["ps", "-p", pid, "-o", "command="], capture_output=True, text=True)
            if cmd.stdout.strip().startswith(str(python) + " "):
                lock = subprocess.run(["/usr/sbin/lsof", "-a", "-p", pid, "-F", "f",
                                       str(STATE / "writer.lock")], capture_output=True)
                if lock.returncode == 0:
                    return
        time.sleep(0.5)
    raise RuntimeError("The release did not acquire the writer lock before the startup timeout")


def deploy(ref):
    """Block live service deployment unconditionally on branch 'tomek'."""
    raise RuntimeError("Live deployment is disabled on branch 'tomek' — offline research only.")


if __name__ == "__main__":
    raise SystemExit("Live deployment is disabled on branch 'tomek' — offline research only.")
