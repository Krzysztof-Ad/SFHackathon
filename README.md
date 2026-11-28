# SF Hackathon

[Competition task, rules and scoring](task/README.md) · [Original and extracted organizer kit](task/) · [Live leaderboard](https://hackathon.ana.secfo.dev/)

[Current strategy and live writer](current.md)

[Research for the Prague Quant Hackathon](research/index.md) covers Second Foundation, previous events, energy markets and trading strategies. Open `research/` as an Obsidian vault or browse the index on GitHub.

## Connect to the game

From the repository root, install the locked Python 3.12 environment and check the live connection.

```sh
uv sync --locked
uv run --locked sf-health
```

The check reads public health, team permissions and game status. During an open round it also reads the round brief and prints the delivery day, product count and UTC deadline. It only sends GET requests.

The client reads `SF_HACKATHON_API_KEY` from the environment. On the configured Mac it can also retrieve the key from Keychain under service `SFHackathon.GameAPI`, account `2Good2BeTrue`. On another machine, supply the environment variable through your secret manager.

Use the same connection in a script or in `uv run python`. The returned object is the organizer's v0.4.9 `GameClient`.

```python
from sfhackathon import connect

with connect() as client:
    status = client.get_game_status()
    print(status["server_time"])
```

See the [client guide](task/sf-hackathon-competition-0.4.9/04_client-guide.md) for market data and the [order rules](task/order-operations.md) before running a writer. The kit's `first_session.py run` replaces the team's live order book.

## Team
2Good2BeTrue
Members:
- Karol Synowiec
- Kamil Januszkiewicz
- Tomasz Podlaszewski
- Krzysztof Adamczyk
