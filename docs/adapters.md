# Adapters & Async Usage

## Provider Adapter Helpers

AgentOS has **zero LLM SDK dependencies**. Adapter helpers format `ContextResult` for common provider APIs:

```python
from agentos import to_anthropic_kwargs, to_openai_messages, to_prompt

# OpenAI-compatible chat completions
messages = to_openai_messages(result, query)
# -> [{"role": "system", "content": DEFAULT_SYSTEM}, {"role": "user", "content": ...}]

# Anthropic Messages API
kwargs = to_anthropic_kwargs(result, query)
# -> {"system": DEFAULT_SYSTEM, "messages": [{"role": "user", "content": ...}]}

# Plain prompt string
prompt = to_prompt(result, query)
```

You can pass a custom `system=...` string to `to_openai_messages` and `to_anthropic_kwargs`. Both helpers serialize `result.context` via `render_untrusted_context` (`{"retrieved_context": ...}`) and separate the `User question:`.

## Async Execution (`aprepare_context`)

`aprepare_context` queries all permitted sources concurrently using `asyncio.gather`:

```python
import asyncio
from agentos import AgentOS


async def main():
    agent = AgentOS(token_budget=500)
    result = await agent.aprepare_context(query, sources, policy)
    return result


result = asyncio.run(main())
```

- Sync and async pipelines share identical planning, policy evaluation, deduplication, optimization, and decision trace semantics.
- `asyncio.CancelledError`, `KeyboardInterrupt`, and `SystemExit` are propagated cleanly rather than swallowed as source errors.
