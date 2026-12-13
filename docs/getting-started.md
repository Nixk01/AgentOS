# Getting Started

AgentOS prepares governed, deduplicated, token-budgeted context for your LLM calls. It never calls an LLM itself—you keep your model client, API keys, and prompts.

## Prerequisites

- Python **3.10**, **3.11**, **3.12**, or **3.13**
- `pydantic>=2.5,<3` (installed automatically)

## 5-Minute Walkthrough

1. **Install AgentOS** (from a local clone while `0.1.0` is pre-PyPI):
   ```bash
   pip install -e .
   ```
2. **Run the built-in CLI demo** (100% offline):
   ```bash
   agentos demo --budget 200
   ```
3. **Run the quickstart script**:
   ```bash
   python examples/quickstart.py
   ```
4. **Integrate into your code**:
   - Wrap your retriever with [`CallableSource`](sources.md#callablesource).
   - Define a [`ContextPolicy`](policies.md).
   - Call `AgentOS(token_budget=...).prepare_context(query, sources, policy)`.
   - Pass `result` to [`to_openai_messages`](adapters.md) or [`to_anthropic_kwargs`](adapters.md).

Next: [Quickstart](quickstart.md) · [API Reference](api-reference.md)
