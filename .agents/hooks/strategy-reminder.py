import hashlib
import json
from pathlib import Path
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]


def strategy_snapshot():
    """Return the names and content digests of the strategy and live execution modules."""
    files = {}
    for pattern in ("strategy*.py", "live*.py", "physical_probe.py"):
        for path in (ROOT / "src").glob(pattern):
            if path.is_file():
                try:
                    files[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
                except FileNotFoundError:
                    continue
    return files


def main():
    """Compare the working tree before and after a Codex tool call and emit a reminder on change."""
    event = json.load(sys.stdin)
    # Key snapshots by checkout and tool call so parallel calls keep separate baselines.
    call = json.dumps([str(ROOT), event["session_id"], event["turn_id"], event["tool_use_id"]])
    key = hashlib.sha256(call.encode()).hexdigest()
    snapshot_path = Path(tempfile.gettempdir()) / f"sfhackathon-strategy-{key}.json"

    if event["hook_event_name"] == "PreToolUse":
        with snapshot_path.open("x") as output:
            json.dump(strategy_snapshot(), output)
        return

    try:
        previous = json.loads(snapshot_path.read_text())
    except FileNotFoundError:
        return
    snapshot_path.unlink(missing_ok=True)

    if previous != strategy_snapshot():
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": (
                    "Strategy or live execution code changed. Read the repository-root "
                    "current.md and update it if this edit changes the current strategy, "
                    "its evidence, caveats, or next steps."
                ),
            },
        }))


if __name__ == "__main__":
    main()
