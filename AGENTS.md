# SFHackathon

## What we're building

Whatever the task will be on the hackathon. This is Second Foundation Hackathon in Prague (28-29 Nov 2026).

## Project layout

Open `research/` as an Obsidian vault. Browse the [research index](research/index.md) to find notes by subject.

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
