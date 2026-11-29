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
TRIAL_ENV = (
    "SF_HACKATHON_TRIAL_ID",
    "SF_HACKATHON_TRIAL_MAX_ROUNDS",
    "SF_HACKATHON_TRIAL_EXPIRES_AT",
    "SF_HACKATHON_TRIAL_LOSS_EUR",
)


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


def writer_pid(python):
    """Return the running writer PID if it matches the release and has opened the writer lock file."""
    service = subprocess.run(["launchctl", "print", f"{DOMAIN}/{LABEL}"], capture_output=True, text=True)
    pid = next((line.split()[-1] for line in service.stdout.splitlines()
                if line.strip().startswith("pid = ")), None)
    if pid:
        cmd = subprocess.run(["ps", "-p", pid, "-o", "command="], capture_output=True, text=True)
        if cmd.stdout.strip().startswith(str(python) + " "):
            lock = subprocess.run(["/usr/sbin/lsof", "-a", "-p", pid, "-F", "f",
                                   str(STATE / "writer.lock")], capture_output=True)
            if lock.returncode == 0:
                return pid
    return None


def wait_for_writer(python, timeout=20):
    """Wait for the selected interpreter to open the trading lock file."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if writer_pid(python):
            return
        time.sleep(0.5)
    raise RuntimeError("The release did not acquire the writer lock before the startup timeout")


def resolve_release(ref):
    """Resolve a local Git ref to its immutable release directory."""
    sha = run("git", "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}",
              capture_output=True).stdout.strip()
    return STATE / "releases" / sha


def prepare_release(release):
    """Build and import-check a detached release before touching the live writer."""
    sha = release.name
    python = release / ".venv/bin/python"
    if not release.exists():
        release.parent.mkdir(parents=True, exist_ok=True)
        run("git", "worktree", "add", "--detach", str(release), sha)
    head = run("git", "rev-parse", "HEAD", cwd=release, capture_output=True).stdout.strip()
    # setuptools leaves an untracked build/ directory after making the release wheel.
    dirty = run("git", "status", "--porcelain", "--", ".", ":(exclude)build",
                cwd=release, capture_output=True).stdout
    if head != sha or dirty:
        raise RuntimeError(f"Release checkout differs from {sha}: {release}")
    env = dict(os.environ, UV_PROJECT_ENVIRONMENT=str(release / ".venv"), UV_LINK_MODE="clone")
    run("uv", "sync", "--locked", "--no-editable", cwd=release, env=env)
    run(str(python), "-I", "-c", "import sfhackathon.live, sf_hackathon_client", cwd=release)


def release_plist(old, release, trial_env=None):
    """Pin the writer to a prepared release and replace any prior trial environment."""
    service = plistlib.loads(old)
    python = release / ".venv/bin/python"
    service["WorkingDirectory"] = str(release)
    service["ProgramArguments"] = ["/usr/bin/caffeinate", "-is", str(python), "-I", "-u", "-m", "sfhackathon.live"]
    env = service.setdefault("EnvironmentVariables", {})
    for name in TRIAL_ENV:
        env.pop(name, None)
    env.update(trial_env or {})
    return plistlib.dumps(service)


def bootout_writer(*, missing_ok=False):
    """Stop the launch job, treating an unloaded job as success when requested."""
    target = f"{DOMAIN}/{LABEL}"
    attempt = subprocess.run(["launchctl", "bootout", target], capture_output=True, text=True)
    if attempt.returncode == 0:
        return
    if missing_ok and subprocess.run(["launchctl", "print", target], capture_output=True).returncode != 0:
        return
    raise RuntimeError(attempt.stderr.strip() or "launchd bootout failed")


def switch_service(old, new):
    """Switch prepared service definitions, restoring the previous one if the new writer cannot start."""
    python = Path(plistlib.loads(new)["WorkingDirectory"]) / ".venv/bin/python"
    save_plist(new)
    try:
        bootout_writer()
        bootstrap()
        wait_for_writer(python)
    except (Exception, KeyboardInterrupt):
        save_plist(old)
        bootout_writer(missing_ok=True)
        bootstrap()
        raise


def deploy(ref):
    """Build an isolated release while the existing writer trades, then switch the launch agent."""
    old = PLIST.read_bytes()
    service = plistlib.loads(old)
    release = resolve_release(ref)
    if service["WorkingDirectory"] == str(release) and not any(
        name in service.get("EnvironmentVariables", {}) for name in TRIAL_ENV
    ):
        print(f"Already pinned to {release.name}")
        return
    prepare_release(release)
    switch_service(old, release_plist(old, release))
    print(f"Live service pinned to {release.name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit", help="Reviewed Git commit SHA or tag to run")
    args = parser.parse_args()
    with (STATE / "deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        deploy(args.commit)
