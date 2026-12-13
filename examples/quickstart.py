"""Offline quickstart: no API keys, no network.

python examples/quickstart.py
"""

from agentos import AgentOS, ContextPolicy, InMemorySource, to_openai_messages
from agentos.policy import SECRET_PATTERNS

# 1. Sources. Wrap your real retrievers with CallableSource; InMemorySource is for demos.
logs = InMemorySource("deployment_logs")
logs.add("release 42 lowered PAYMENT_TIMEOUT_MS from 5000 to 500 in payment-api", id="cfg")
logs.add("release 42 lowered PAYMENT_TIMEOUT_MS from 5000 to 500 in payment-api", id="cfg-dup")
logs.add("payment-api debug api_key=sk-live-abcdefghijklmnopqrstuvwxyz status=500", id="leak")
logs.add("cafeteria menu for tuesday: soup", id="noise")

customers = InMemorySource("customer_records")
customers.add("jane@example.com reported payment-api 500 errors", id="c1", labels=["pii"])

# 2. Policy: what may reach the model. Deny always wins.
policy = ContextPolicy(
    name="incident",
    allow_sources=["deployment_logs"],
    deny_sources=["customer_records"],
    deny_patterns=SECRET_PATTERNS,
)

# 3. Prepare context.
query = "why is the payment api returning 500 errors after release 42?"
result = AgentOS(token_budget=300).prepare_context(query, [logs, customers], policy)

print(result.explain())
print("\n--- context ---")
print(result.context)

# 4. Hand it to YOUR model client. AgentOS never calls an LLM.
messages = to_openai_messages(result, query)
print("\n--- ready for your LLM client ---")
print(messages[1]["content"][:120], "...")
