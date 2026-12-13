# Quickstart

This walkthrough mirrors [examples/quickstart.py](../examples/quickstart.py) and runs completely offline.

## 1. Create Context Sources

```python
from agentos import AgentOS, ContextPolicy, InMemorySource, to_openai_messages
from agentos.policy import SECRET_PATTERNS

logs = InMemorySource("deployment_logs")
logs.add("release 42 lowered PAYMENT_TIMEOUT_MS from 5000 to 500 in payment-api", id="cfg")
logs.add("release 42 lowered PAYMENT_TIMEOUT_MS from 5000 to 500 in payment-api", id="cfg-dup")
logs.add("payment-api debug api_key=sk-live-abcdefghijklmnopqrstuvwxyz status=500", id="leak")

customers = InMemorySource("customer_records")
customers.add("jane@example.com reported payment-api 500 errors", id="c1", labels=["pii"])
```

## 2. Define a Policy

```python
policy = ContextPolicy(
    name="incident",
    allow_sources=["deployment_logs"],
    deny_sources=["customer_records"],
    deny_patterns=SECRET_PATTERNS,
)
```

## 3. Prepare Context

```python
query = "why is the payment api returning 500 errors after release 42?"
result = AgentOS(token_budget=300).prepare_context(query, [logs, customers], policy)

print(result.explain())
print(result.context)
```

What happened:
1. `customer_records` was **skipped** before retrieval (`deny_sources`).
2. `deployment_logs/leak` was **denied** (`SECRET_PATTERNS`).
3. `deployment_logs/cfg-dup` was **deduplicated** against `cfg`.
4. `deployment_logs/cfg` was **selected** within the 300-token budget.

## 4. Hand Off to Your LLM Client

```python
messages = to_openai_messages(result, query)
# Pass `messages` to OpenAI(...).chat.completions.create(model=..., messages=messages)
```

AgentOS never imports an LLM SDK or sends network requests.
