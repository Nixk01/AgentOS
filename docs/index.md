# AgentOS Documentation

<img src="../assets/agentos-banner-card.png" alt="AgentOS" width="320" />

**AgentOS** (`agentos-context` v0.1.0 alpha) is a policy-aware context budgeting SDK for AI agents and RAG pipelines.

## Learning Path

1. **[Getting Started](getting-started.md)** — Understand what AgentOS does and run your first query in 5 minutes.
2. **[Installation](installation.md)** — Install on Windows, macOS, or Linux (PyPI, local clone, or wheel).
3. **[Quickstart](quickstart.md)** — Step-by-step walkthrough of sources, policies, budgeting, and adapters.

## Core Concepts & Guides

- **[Architecture](architecture.md)** — Pipeline stages (`plan -> govern -> retrieve -> dedupe -> optimize -> render`), scoring formula, and extension points.
- **[Policies](policies.md)** — Allow/deny globs, `SECRET_PATTERNS`, redaction, age caps, YAML/JSON loading, and fail-closed rules.
- **[Sources & Retrieval](sources.md)** — `InMemorySource`, `CallableSource`, custom `ContextSource`, and async `aretrieve`.
- **[Optimization](optimization.md)** — `BudgetOptimizer`, pinned items, MMR redundancy penalty, recency decay, and ordering.
- **[Adapters & Async](adapters.md)** — `to_openai_messages`, `to_anthropic_kwargs`, `to_prompt`, and `aprepare_context`.
- **[Security](security.md)** — Threat model, exception sanitization, and prompt-injection limitations.

## Reference & Operations

- **[API Reference](api-reference.md)** — Every symbol in `agentos.__all__` with signatures, defaults, and examples.
- **[CLI](cli.md)** — `agentos --version`, `agentos demo`, and `agentos benchmark`.
- **[Benchmarks](benchmark.md)** — Synthetic evaluation harness (`agentos.eval`) and caveats.
- **[Troubleshooting & FAQ](troubleshooting.md)** — Common installation/runtime issues and answers.
