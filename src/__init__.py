"""Team connection settings for the organizer's game client."""

import os
import subprocess
import sys

from sf_hackathon_client import GameClient

BASE_URL = "https://hackathon.ana.secfo.dev"


def connect() -> GameClient:
    """Return the official client using the environment or macOS Keychain key. Close it after use."""
    key = os.environ.get("SF_HACKATHON_API_KEY", "").strip()
    if not key and sys.platform == "darwin":
        entry = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-s", "SFHackathon.GameAPI",
             "-a", "2Good2BeTrue", "-w"],
            capture_output=True, text=True,
        )
        if entry.returncode == 0:
            key = entry.stdout.strip()
    if not key:
        raise RuntimeError("Set SF_HACKATHON_API_KEY or unlock the SFHackathon.GameAPI Keychain entry.")
    return GameClient(BASE_URL, key)
