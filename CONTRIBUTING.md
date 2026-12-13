# Contributing

Thanks for helping. AgentOS is small on purpose; the most useful contributions are bug reports
with a failing test, source adapters, policy edge cases, and benchmark tasks from real workloads.

## Setup

```bash
git clone <your fork>
cd agentos
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Before you open a PR

```bash
ruff format .
ruff check .
mypy
pytest
```

CI runs the same on Python 3.10 to 3.13.

## Ground rules

* **Policy changes need tests for the failure direction.** Show that a denied item stays denied,
  and that errors deny rather than allow.
* **No new runtime dependencies** without discussion. The core depends only on pydantic.
* **No network or LLM calls in the core package or in tests.**
* **Public models are a contract.** Additive changes are fine; renaming or removing fields needs
  a note in the changelog.
* **Benchmark claims must be reproducible.** If you add numbers to the docs, include the command
  that produced them and say what the data is.

## Adding a source adapter

Subclass `ContextSource` (or wrap a function with `CallableSource`), return `ContextItem`s with
scores in [0, 1] when you have them, and add a test using a fake client rather than a live service.
Third-party integrations that need heavy dependencies should live behind an optional extra.

## Reporting bugs

Include the policy, the sources (or a minimal fake), the query, and `result.explain()` output.
Security issues: see [SECURITY.md](SECURITY.md); do not open a public issue.
