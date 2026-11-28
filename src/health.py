"""Read public health, team access and the current auction from the game API."""

import sys

import httpx

from sfhackathon import BASE_URL, connect


def main() -> int:
    """Print a read-only connection snapshot and return a nonzero status on failure."""
    try:
        response = httpx.get(f"{BASE_URL}/healthz", timeout=10, follow_redirects=False)
        response.raise_for_status()
        if response.json() != {"status": "ok"}:
            raise ValueError("Unexpected public health response")
        print("Public health OK")
        with connect() as client:
            team = client.get_team()
            access = "read-only" if team["read_only"] else "write-enabled"
            print(f"Team {team['name']} ({access})")
            status = client.get_game_status()
            game = status.get("game")
            print(f"Game {game['state'] if game else 'inactive'} at {status['server_time']}")
            current = status.get("current_round")
            if current:
                print(f"Round {current['id']} ({current['state']})")
                if current["state"] == "open":
                    brief = client.get_round_brief(current["id"])
                    print(f"Delivery {brief['delivery_day']}, {len(brief['products'])} products")
                    print(f"Submission deadline {current['submission_deadline']}")
    except (httpx.HTTPError, ValueError, RuntimeError) as error:
        print(f"Connection check failed: {error}", file=sys.stderr)
        return 1
    return 0
