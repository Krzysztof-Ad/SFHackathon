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
    release_dir = str(python.parents[2])
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        # Homebrew framework Python rewrites argv[0] to the framework binary, so match either argv or cwd.
        lock = subprocess.run(["/usr/sbin/lsof", "-t", str(STATE / "writer.lock")], capture_output=True, text=True)
        for pid in lock.stdout.split():
            cmd = subprocess.run(["ps", "-p", pid, "-o", "command="], capture_output=True, text=True)
            if cmd.stdout.strip().startswith(str(python) + " "):
                return
            cwd = subprocess.run(["/usr/sbin/lsof", "-a", "-p", pid, "-d", "cwd", "-Fn"],
                                 capture_output=True, text=True)
            if f"\nn{release_dir}\n" in f"\n{cwd.stdout}\n":
                return
        time.sleep(0.5)
    raise RuntimeError("The release did not acquire the writer lock before the startup timeout")


def deploy(ref):
    """Build an isolated release while the existing writer trades, then switch the launch agent."""
    old = PLIST.read_bytes()
    service = plistlib.loads(old)
    sha = run("git", "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}",
              capture_output=True).stdout.strip()
    release = STATE / "releases" / sha
    python = release / ".venv/bin/python"
    if service["WorkingDirectory"] == str(release):
        print(f"Already pinned to {sha}")
        return
    if not release.exists():
        release.parent.mkdir(parents=True, exist_ok=True)
        run("git", "worktree", "add", "--detach", str(release), sha)
    head = run("git", "rev-parse", "HEAD", cwd=release, capture_output=True).stdout.strip()
    # setuptools leaves an untracked build/ directory after making the release wheel.
    dirty = run("git", "status", "--porcelain", "--", ".", ":(exclude)build",
                cwd=release, capture_output=True).stdout
    if head != sha or dirty:
        raise RuntimeError(f"Release checkout differs from {sha}: {release}")
    env = dict(os.environ, UV_PROJECT_ENVIRONMENT=str(release / ".venv"), UV_LINK_MODE="copy")
    run("uv", "sync", "--locked", "--no-editable", cwd=release, env=env)
    run(str(python), "-I", "-c", "import sfhackathon.live, sf_hackathon_client", cwd=release)

    service["WorkingDirectory"] = str(release)
    service["ProgramArguments"] = ["/usr/bin/caffeinate", "-is", str(python), "-I", "-u", "-m", "sfhackathon.live"]
    target = f"{DOMAIN}/{LABEL}"
    run("launchctl", "bootout", target)
    try:
        save_plist(plistlib.dumps(service))
        bootstrap()
        wait_for_writer(python)
    except (Exception, KeyboardInterrupt):
        subprocess.run(["launchctl", "bootout", target], capture_output=True)
        save_plist(old)
        bootstrap()
        raise
    print(f"Live service pinned to {sha}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit", help="Reviewed Git commit SHA or tag to run")
    args = parser.parse_args()
    with (STATE / "deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        deploy(args.commit)
