<div align="center">

<img src="assets/agentos-banner-card.png" alt="AgentOS — Context Orchestration Infrastructure for AI Agents" width="520" />

# AgentOS

**Policy-aware context budgeting and decision traces for AI agents and RAG pipelines.**

[![CI](https://github.com/aspathak2705/AgentOS/actions/workflows/ci.yml/badge.svg)](https://github.com/aspathak2705/AgentOS/actions/workflows/ci.yml)
[![Python 3.10–3.13](https://img.shields.io/badge/python-3.10%20|%203.11%20|%203.12%20|%203.13-blue.svg)](https://www.python.org/downloads/)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Status: v0.1.0 Alpha](https://img.shields.io/badge/status-v0.1.0--alpha-orange.svg)](CHANGELOG.md)

[Installation](#installation) · [Quickstart](#quickstart) · [Documentation](docs/index.md) · [API Reference](docs/api-reference.md) · [Security](SECURITY.md)

</div>

---

## What is AgentOS?

**AgentOS** is a lightweight, provider-agnostic Python SDK (`agentos-context`, imported as `agentos`) that sits between your retrievers and your LLM client. Given a query, registered sources, and a policy, it returns a context block that is:

- **Permitted** — denied sources, labels, regex patterns, and expired items never reach the output.
- **Deduplicated** — exact duplicates (case- and whitespace-insensitive) are collapsed while preserving provenance.
- **Budget-fitted** — pinned items and high-value non-redundant items are selected under a hard token budget.
- **Auditable** — every `ContextResult` includes per-stage metrics and a complete `decisions` trace explaining what was kept, redacted, or dropped.

> **Project Maturity: `v0.1.0` (Alpha)**  
> APIs may evolve before `1.0`. Default token counts use a `ceil(chars / 4)` estimate unless you pass your own tokenizer. AgentOS prepares context; **your application retains full control** of LLM providers, API keys, inference calls, and prompts.

---

## Why Context Orchestration?

| Challenge in RAG & Agents | How AgentOS Handles It |
|---|---|
| **Too much retrieved text** | Enforces per-source `retrieve_limit` and a hard `token_budget` across all sources. |
| **Duplicate / near-duplicate chunks** | Exact-duplicate removal in `assembly` + MMR-style redundancy penalty (`mmr_lambda`) in `BudgetOptimizer`. |
| **Secrets or PII leaking to the LLM** | `ContextPolicy` supports `deny_sources`, `deny_labels`, `deny_patterns` (including `SECRET_PATTERNS`), `redact_patterns`, and `max_age_days`. |
| **Untrusted retrieved content** | Provider helpers serialize context as a JSON value (`{"retrieved_context": ...}`) with explicit untrusted-data instructions. |
| **Opaque retrieval decisions** | Every call returns `result.explain()`, `result.decisions`, `result.provenance`, and `result.metrics`. |

---

## How It Works

```mermaid
flowchart LR
    Q[Query + Sources + Policy] --> P[1. Plan<br/>RuleBasedPlanner]
    P --> RPOL[2. Resolve Policy<br/>Fail closed on no match]
    RPOL --> SKIP[3. Skip Denied Sources]
    SKIP --> RET[4. Retrieve<br/>Sync or Async]
    RET --> EVAL[5. Govern Per Item<br/>Deny & Redact]
    EVAL --> DED[6. Deduplicate<br/>Exact content key]
    DED --> OPT[7. Optimize<br/>BudgetOptimizer + MMR]
    OPT --> REN[8. Render<br/>tagged / plain]
    REN --> CHK[9. Final Policy Re-check<br/>PolicyViolationError]
    CHK --> RES[ContextResult]
```

1. **Plan (`RuleBasedPlanner`)**: Classifies the query using deterministic keyword rules (no LLM call), sets `recency_weight`, and identifies preferred sources.
2. **Govern (`ContextPolicy` / `EffectivePolicy`)**: Merges matching policies (deny wins, allow lists intersect, smallest caps win) and fails closed if policies are provided but none match.
3. **Retrieve (`ContextSource`)**: Queries only permitted sources (synchronously or concurrently via `aprepare_context`), enforcing `retrieve_limit` at the orchestration boundary and isolating source failures.
4. **Deduplicate (`assembly.dedupe`)**: Drops exact duplicates (case/whitespace normalized), keeping the highest-scored / newest survivor.
5. **Optimize (`BudgetOptimizer`)**: Places `pinned` items first, filters by `min_relevance`, and greedily selects items by relevance, recency, and reliability minus an MMR redundancy penalty under the hard token budget.
6. **Render & Re-check (`render` + `PolicyViolationError`)**: Formats items (`tagged` or `plain`), trims if positional headers exceed budget, and runs a final defense-in-depth policy check before returning `ContextResult`.

---

## Technology Stack

| Layer | Technology | Notes |
|---|---|---|
| **Runtime** | Python `>=3.10` (3.10–3.13), `pydantic>=2.5,<3` | Single runtime dependency |
| **Optional Extra** | `pyyaml>=6` (`agentos-context[yaml]`) | Needed only for `.yaml`/`.yml` policy files |
| **Build & Packaging** | `hatchling` | PEP 517 build backend, includes `py.typed` |
| **Quality & CI** | `pytest`, `ruff`, `mypy` (strict), GitHub Actions | Tested across Python 3.10–3.13 in CI |
| **Provider Helpers** | `to_openai_messages`, `to_anthropic_kwargs`, `to_prompt` | Pure dict/string builders — **no LLM SDK dependencies** |

---

## Installation

* **PyPI distribution name:** `agentos-context`
* **Python import name:** `agentos`
* **Supported Python versions:** 3.10, 3.11, 3.12, 3.13

> **Note:** Until `agentos-context==0.1.0` is published to PyPI, install directly from the cloned repository or a built wheel.

**Windows PowerShell**
```powershell
# From PyPI (once published)
py -m pip install agentos-context

# Or from a local repository clone
git clone https://github.com/aspathak2705/AgentOS.git
cd AgentOS
py -m pip install -e ".[yaml]"

# Verify installation
python -c "import agentos; print(agentos.__version__)"
agentos --version
```

**macOS / Linux**
```bash
# From PyPI (once published)
python3 -m pip install agentos-context

# Or from a local repository clone
git clone https://github.com/aspathak2705/AgentOS.git
cd AgentOS
python3 -m pip install -e ".[yaml]"

# Verify installation
python3 -c "import agentos; print(agentos.__version__)"
agentos --version
```

See [docs/installation.md](docs/installation.md) and [docs/troubleshooting.md](docs/troubleshooting.md) for virtual environments and common setup issues.

---

## Quickstart

This example runs 100% offline with no API keys (`examples/quickstart.py`):

```python
from agentos import AgentOS, ContextPolicy, InMemorySource, to_openai_messages
from agentos.policy import SECRET_PATTERNS

# 1. Define sources (use CallableSource to wrap your real retriever)
logs = InMemorySource("deployment_logs")
logs.add("release 42 lowered PAYMENT_TIMEOUT_MS from 5000 to 500 in payment-api", id="cfg")
logs.add("release 42 lowered PAYMENT_TIMEOUT_MS from 5000 to 500 in payment-api", id="cfg-dup")
logs.add("payment-api debug api_key=sk-live-abcdefghijklmnopqrstuvwxyz status=500", id="leak")

customers = InMemorySource("customer_records")
customers.add("jane@example.com reported payment-api 500 errors", id="c1", labels=["pii"])

# 2. Define a policy (deny always wins)
policy = ContextPolicy(
    name="incident",
    allow_sources=["deployment_logs"],
    deny_sources=["customer_records"],
    deny_patterns=SECRET_PATTERNS,
)

# 3. Prepare policy-checked, budget-fitted context
query = "why is the payment api returning 500 errors after release 42?"
result = AgentOS(token_budget=300).prepare_context(query, [logs, customers], policy)

print(result.explain())
print("\n--- context ---")
print(result.context)

# 4. Shape into provider messages for YOUR LLM client
messages = to_openai_messages(result, query)
```

---

## Key Features

- **Policy Engine (`ContextPolicy`, `load_policy`)**: Source/label globs, regex denial (`deny_patterns`), regex redaction (`redact_patterns`), age caps (`max_age_days`), token caps (`max_context_tokens`), JSON and YAML loading, fail-closed defaults.
- **Custom Sources (`ContextSource`, `CallableSource`, `InMemorySource`)**: Wrap any vector DB, SQL query, or API with `CallableSource`, or use the built-in BM25 `InMemorySource` for tests and small corpora.
- **Sync & Async Pipelines**: `AgentOS.prepare_context(...)` and `await AgentOS.aprepare_context(...)` share the same policy, dedupe, and optimization semantics.
- **Budget Optimization (`BudgetOptimizer`)**: Combines relevance, recency decay, reliability, and Jaccard MMR redundancy penalty under a hard token cap.
- **Provider Helpers (`adapters.py`)**: `to_openai_messages`, `to_anthropic_kwargs`, and `to_prompt` isolate retrieved context inside JSON and keep user queries separate.
- **Evaluation & CLI (`agentos.eval`, `agentos`)**: Built-in synthetic benchmark harness (`compare`) and CLI (`agentos demo`, `agentos benchmark`).

---

## CLI

```bash
agentos --version                      # Print installed version (agentos 0.1.0)
agentos demo --budget 200              # Run offline incident-investigation demo
agentos benchmark --budgets 150 300    # Compare naive baseline vs AgentOS (synthetic data)
agentos benchmark --budgets 300 --json # Emit machine-readable JSON metrics
```

See [docs/cli.md](docs/cli.md) for all flags and example output.

---

## Security & Limitations

- **Scope**: Governance applies only to context flowing through `AgentOS.prepare_context` / `aprepare_context`.
- **Best-effort secret patterns**: `SECRET_PATTERNS` catches common credential formats as a safety net; enforce real tenant/user authorization inside your retrievers.
- **Prompt-injection mitigation**: `to_prompt`, `to_openai_messages`, and `to_anthropic_kwargs` serialize retrieved context as JSON data and instruct the model to treat it as untrusted reference material. **This is a mitigation, not a complete prompt-injection guarantee.**
- **Token estimation**: Default `approx_tokens` (`ceil(chars / 4)`) is an estimate; pass a real tokenizer via `AgentOS(tokenizer=...)` for strict limits.

Read [SECURITY.md](SECURITY.md) and [docs/security.md](docs/security.md) for details and vulnerability reporting.

---

## Benchmarks (Synthetic Dataset)

`agentos benchmark` compares a naive "top-k until budget full" baseline against `AgentOS` on deterministic synthetic tasks (`incident_payment_500` and `support_refund_policy`). It measures **context-level** coverage, forbidden-string leaks, token usage, and latency without calling an LLM.

See [docs/benchmark.md](docs/benchmark.md) for full measured results and methodological caveats.

---

## Documentation

| Document | Description |
|---|---|
| [Documentation Home](docs/index.md) | Overview and learning path |
| [Getting Started](docs/getting-started.md) | First 5 minutes with AgentOS |
| [Installation](docs/installation.md) | Windows, macOS, Linux, and extras |
| [Quickstart](docs/quickstart.md) | Walkthrough of the core pipeline |
| [Architecture](docs/architecture.md) | Pipeline stages, scoring, and extension points |
| [Policies](docs/policies.md) | Rule fields, precedence, YAML/JSON loading |
| [Sources & Retrieval](docs/sources.md) | `InMemorySource`, `CallableSource`, custom `ContextSource` |
| [Optimization](docs/optimization.md) | `BudgetOptimizer`, MMR, recency, and ordering |
| [Adapters & Async](docs/adapters.md) | OpenAI/Anthropic helpers and `aprepare_context` |
| [API Reference](docs/api-reference.md) | Every public export in `agentos.__all__` |
| [CLI](docs/cli.md) | `agentos demo` and `agentos benchmark` |
| [Security](docs/security.md) | Threat model, fail-closed design, prompt boundaries |
| [Benchmarks](docs/benchmark.md) | Synthetic evaluation harness and caveats |
| [Troubleshooting & FAQ](docs/troubleshooting.md) | Common errors and answers |

---

## Project Structure

```text
AgentOS/
├── assets/                 # Original SVG logo, icon, and banner
├── docs/                   # User guides, architecture, policies, API reference
├── examples/               # Runnable offline examples (quickstart.py, custom_source.py)
├── src/agentos/            # Core SDK package (models, policy, sources, optimizer, cli, eval)
├── tests/                  # Pytest suite (117 unit, parity, and security regression tests)
├── .github/workflows/      # CI matrix (Python 3.10–3.13, ruff, mypy, pytest, build, twine)
├── CHANGELOG.md
├── CONTRIBUTING.md
├── LICENSE                 # Apache-2.0
├── SECURITY.md
└── pyproject.toml
```

---

## Contributing & License

Contributions are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) for local dev setup (`pip install -e ".[dev]"`), test/lint commands (`ruff`, `mypy`, `pytest`), and ground rules.

**License:** AgentOS is licensed under the **Apache License, Version 2.0**. See [LICENSE](LICENSE) for full terms, including permissions for commercial use, modification, and redistribution subject to notice, attribution, and patent provisions.

**Maintainer:** [@aspathak2705](https://github.com/aspathak2705) · [Issues](https://github.com/aspathak2705/AgentOS/issues) · [Security Policy](SECURITY.md)
