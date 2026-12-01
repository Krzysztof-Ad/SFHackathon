# Operations

The competition ended on 29 November 2026. [`src/strategy.py`](../src/strategy.py) contains the final V11 model. [Strategy history](strategy-history.md) covers earlier releases, with individual deployments recorded in the [event log](team/operations-log.md).

## Local replay

From the repository root, install the locked Python 3.12 environment and point the replay at a ledger captured by the competition writer.

```sh
uv sync --locked
uv run --locked python -m sfhackathon.strategy replay --ledger /path/to/ledger.sqlite3
```

The default ledger is `~/.local/state/sfhackathon/live/ledger.sqlite3`. The replay scores the 180 MW phase after a 20-day warm-up, uses the observed clearing price to estimate fills, and applies two settlement-feedback assumptions. Experiment-specific inputs and commands are documented in the [research index](../research/index.md). Historical archive access came from the organizer’s game API. [Data and release timing](../task/data-and-timing.md)

## Read-only API commands

When you have game access, supply `SF_HACKATHON_API_KEY` through your environment or macOS Keychain. The Keychain service is `SFHackathon.GameAPI`. `SF_HACKATHON_TEAM` selects the Keychain account and the expected writer identity. Its default is `2Good2BeTrue`.

```sh
uv run --locked sf-health
uv run --locked python -m sfhackathon.results
uv run --locked python -m sfhackathon.strategy preview
```

`sf-health` reports connectivity, identity, and game status. `results` reads official cumulative P&L and defaults to the latest accepted round in the local ledger. `preview` reads the brief for an open round and uses the local ledger to construct a book without submitting it.

## Live writer

The macOS `launchd` service `dev.sfhackathon.live` ran a pinned Git checkout. On its configured host, `./trade status` inspects the service, `./trade log` tails its log, and `./trade on` or `./trade off` starts or stops it. `python3 src/deploy_live.py COMMIT_SHA` promotes a commit for an existing, loaded launch agent.

The writer, the organizer’s first-session `run` command, and the sample bot can all submit live orders. Each accepted submission replaces the whole book. Use a single writer and read the current round’s deadlines and limits. [Order operations](../task/order-operations.md)

The pre-60 MW production baseline is tagged [`baseline/v3-live`](https://github.com/Krzysztof-Ad/SFHackathon/tree/baseline/v3-live). The standalone aggressive V4 challenger can be found at [`887a097`](https://github.com/Krzysztof-Ad/SFHackathon/blob/887a097/src/strategy_aggressive.py), alongside its matching model interfaces.
