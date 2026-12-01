# Second Foundation Quant Hackathon 2026

**2Good2BeTrue finished 5th out of 21 teams** in Prague on 28–29 November 2026.

We built a Python trader for 24 hourly products in a simulated electricity market. It forecast the spread between settlement and the day-ahead auction, then priced and sized orders around expected fills. [Competition and scoring](task/README.md)

## Repository

- [`src/`](src/) contains the forecasting models, order planner, and competition client integration.
- [`docs/`](docs/) covers the strategy history, operations, and team notes.
- [`research/`](research/index.md) contains experiment write-ups, replay scripts, and results. It also opens as an Obsidian vault.
- [`task/`](task/) contains the rules, data guide, and organizer’s v0.4.9 kit.

## Start here

```sh
uv sync --locked
```

The project uses Python 3.12. For local replay and API commands, see the [operations guide](docs/operations.md). For what we tried and how it went, see the [strategy history](docs/strategy-history.md).

## Team

- [Karol Synowiec](https://github.com/LoloxonCc)
- [Kamil Januszkiewicz](https://github.com/kjanuszkiewicz1804)
- [Tomasz Podlaszewski](https://github.com/tpodlaszewski-sketch)
- [Krzysztof Adamczyk](https://github.com/Krzysztof-Ad)
