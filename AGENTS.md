# SFHackathon

## What we're building

Second Foundation Hackathon, Prague, 28–29 November 2026. Use the [task-alignment skill](.agents/skills/task-alignment/SKILL.md) before proposing, implementing, reviewing or correcting anything that depends on competition rules. Start with the [competition task and goals](task/README.md). The organizer's v0.4.9 kit supersedes the pre-briefing floor notes. Follow later organizer announcements and the active round's API constraints when settings change.

- Optimize cumulative EUR P&L across rounds. A round is one delivery day with one day-ahead auction covering 24 hourly products. Compute P&L as `signed filled MWh × (realised hourly price − uniform clearing price)`. Buys are positive and sells negative. The realised hourly price averages four quarter-hour prices. The game settles positions automatically. Independent buys and sells are allowed.
- Build features only from information available at the simulated gate, 12:00 UTC on D−1. Use released outcomes as labels. Current-round cleared curves become available after settlement. Historical data contain zero team orders. Other teams and our bids can change both clearing and settlement. See [data and timing](task/data-and-timing.md).
- Use the brief's UTC products, inclusive price bounds, per-side MW sums and per-side row limits. Round lengths change from 30 minutes to 60, 30 and 20 seconds. Check the server deadline before writing. Use one order writer per team. All teammates share the key’s request budget. Each accepted submission replaces the entire round book. Retry uncertain writes with the identical round, UUID, revision and payload. Keep the key and signed data URLs private. See [order operations](task/order-operations.md).
- Treat the kit's first-session run and toy bot as live writers. For local research or documentation, use read-only commands. The organizer's schedule, phase limits and submission budgets are in the [task guide](task/README.md#competition-clock-and-caps).

## Project layout

Put team Python code directly in `src/`. This directory is the `sfhackathon` package. Keep the organizer's client in the extracted kit under `task/`.

Use the normal checkout for model development. The live writer runs from a separate pinned release. Promote a specific commit only when a live deployment is requested, using the command in [operations](docs/operations.md#live-writer).

Open `research/` as an Obsidian vault. Browse the [research index](research/index.md) to find notes by subject.

When choosing the next paper experiment, check [team ideas](docs/ideas/index.md) for teammate proposals added since the last review. Load [add-idea](.agents/skills/add-idea/SKILL.md) when asked to capture an idea and [validate-idea](.agents/skills/validate-idea/SKILL.md) whenever you assess a listed idea, including during self-directed research.

Read [operations](docs/operations.md) before changing strategy or live execution code. Update it in the same change when the strategy, its evidence, caveats, or next steps change. The shared [Codex hooks](.codex/hooks.json) remind you after a tool changes `src/strategy*.py` or `src/live*.py`. Review and trust the hook definitions in Codex with `/hooks` to activate the reminder in your local sessions. When moving or adding strategy or live execution code outside those patterns, extend the paths in the [hook script](.agents/hooks/strategy-reminder.py).

## Python setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run this from the repository root after cloning or pulling dependency changes:

```sh
uv sync --locked
```

This creates a local `.venv/` with Python 3.12 and the package versions in `uv.lock`. Run scripts with `uv run python`. To share a new dependency, run `uv add PACKAGE` and commit both `pyproject.toml` and `uv.lock` together.

## Style

- Use Ponytail when choosing an implementation or reviewing a change for unnecessary complexity. Look for an existing implementation first.
- Give public APIs and non-obvious helpers a short comment for IDE hover. Describe the operation, what its arguments mean, and what it returns. Include details that affect the caller, such as units, coordinate space, or what happens when an ID is missing. Keep inline comments for decisions whose reason is hard to infer.
- Choose algorithms around expected model sizes and frequent edits. Avoid repeated scans, unnecessary allocations, and cloning large geometry buffers when borrowing suffices. If a faster approach needs extra memory or complexity, use a representative model to understand the tradeoff before adopting it.

## Verification

Write or run tests and automated checks only when explicitly requested. When verification is requested, prefer walking through the affected task by hand and reporting the observed result. This preference also applies when using Ponytail.
