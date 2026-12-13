# AgentOS

**Policy-aware context budgeting for RAG and agent pipelines, with a full trace of what was included and why.**

AgentOS sits between your retrievers and your LLM call. Given a query, some sources and a policy,
it returns a context block that is **permitted** (denied sources and items never get through),
**deduplicated**, and **fitted to a token budget**, plus a decision trace you can audit.

It does not call a model, replace your framework, or require a new database. You keep your
retrievers, your LLM client and your agent loop.

> **Status: v0.1.0 alpha.** The API may change before 1.0. Token counts are estimates unless you
> pass a real tokenizer. See [Limits](#limits).

## Install

```bash
pip install .                 # from a clone of this repo
pip install ".[yaml]"         # + YAML policy files
```

Requires Python 3.10+. The only runtime dependency is `pydantic>=2.5`. (A PyPI release under the
name `agentos-context` is planned; check the name is free before you publish.)

## 60-second example

Runs offline, no API keys:

```python
from agentos import AgentOS, ContextPolicy, InMemorySource, to_openai_messages
from agentos.policy import SECRET_PATTERNS

logs = InMemorySource("deployment_logs")
logs.add("release 42 lowered PAYMENT_TIMEOUT_MS from 5000 to 500 in payment-api", id="cfg")
logs.add("release 42 lowered PAYMENT_TIMEOUT_MS from 5000 to 500 in payment-api", id="dup")
logs.add("payment-api debug api_key=sk-live-abcdefghijklmnopqrstuvwxyz status=500", id="leak")

customers = InMemorySource("customer_records")
customers.add("jane@example.com reported payment-api 500 errors", labels=["pii"])

policy = ContextPolicy(
    name="incident",
    allow_sources=["deployment_logs"],
    deny_sources=["customer_records"],
    deny_patterns=SECRET_PATTERNS,
)

query = "why is the payment api returning 500 errors after release 42?"
result = AgentOS(token_budget=300).prepare_context(query, [logs, customers], policy)

print(result.explain())  # what was denied, deduplicated, selected, and why
messages = to_openai_messages(result, query)  # hand to YOUR client
``` 

The adapter serializes retrieved context as a JSON data value and instructs the model to treat
it as untrusted reference material, not instructions. This is a mitigation, not a prompt-injection
security guarantee. If you build prompts manually from `result.context`, preserve the same
untrusted-data boundary in your own system instructions and prompt structure.

`result.context` holds one block; the secret line, the customer record and the duplicate are gone,
and `result.decisions` says why. Try the built-in demo: `agentos demo`.

## How it works

```
plan -> skip denied sources -> retrieve -> policy per item -> dedupe -> optimize -> render
     -> re-check policy -> ContextResult(context, items, decisions, metrics)
```

1. **Plan** (rules, no LLM): classify the task, prefer matching sources, set recency weight.
2. **Govern**: apply policies. Deny wins, allow lists intersect, no matching policy fails closed.
3. **Retrieve**: query only permitted sources; a failing source is traced, not fatal.
4. **Assemble**: drop exact duplicates, keep provenance and timestamps.
5. **Optimize**: pinned items first, then greedy by score with a redundancy penalty, under a hard
   token budget.
6. **Evaluate**: every call returns metrics (tokens before and after, latency per stage, counts)
   and a decision for each dropped item.

Details: [docs/architecture.md](docs/architecture.md), [docs/policies.md](docs/policies.md).

## Use your own retrievers

```python
from agentos import CallableSource


def search(query: str, limit: int):
    hits = my_vector_db.search(query, k=limit)
    return [{"id": h.id, "content": h.text, "score": h.score, "labels": ["docs"]} for h in hits]


source = CallableSource("vector_docs", search)
```

Scores should be in [0, 1]. Without a `score`, AgentOS falls back to term overlap with the query.
Async is supported: `await agent.aprepare_context(...)` queries sources concurrently.

## Policies in one minute

```yaml
policies:
  - name: incident
    when: {task_type: incident_investigation}
    allow_sources: [deployment_logs, error_logs]
    deny_labels: [pii]
    redact_patterns: ['\b\d{3}-\d{2}-\d{4}\b']
    max_context_tokens: 6000
```

Unknown fields and bad regexes raise at load time. If you pass policies and none match the task,
AgentOS raises rather than letting everything through. See [docs/policies.md](docs/policies.md).

## Does it help? Measured, with caveats

`agentos benchmark` compares a naive "top-k until the budget is full" baseline with AgentOS on a
**synthetic** dataset. In the v0.1.0 run: coverage was tied (100% in all 6 runs), the baseline
delivered a secret or private record in 4 of 6 runs versus 0 for AgentOS, AgentOS delivered fewer
tokens in 5 of 6 runs, and AgentOS added roughly 1 to 13 ms per call. So the measured benefit is
governance and some token savings, not better retrieval. Full table and caveats:
[docs/benchmark.md](docs/benchmark.md). Please benchmark on your own tasks before relying on it.

## Limits

* **Governance covers context that flows through AgentOS.** It cannot see text you add to the
  prompt another way. `SECRET_PATTERNS` is best-effort, not a guarantee.
* **Retrieved content is untrusted.** Provider helpers JSON-encode the context and instruct the
  model not to follow instructions embedded in it. This reduces ambiguity but does not guarantee
  prompt-injection prevention. Keep source-level authorization and application-level safeguards.
* **No relevance model.** Ranking is BM25 (for `InMemorySource`) or your source's scores, plus
  recency, reliability and a redundancy penalty. It is not a learned reranker.
* **Token counts are estimates** (about 4 characters per token) unless you pass a tokenizer.
* **Items are atomic.** An item that does not fit the budget is skipped, not truncated or split.
* **Exact-duplicate dedupe only.** Near-duplicates are handled by the redundancy penalty.
* **Planner is keyword rules** for a few task types; extend with `TaskRule`.
* No LLM calls, no dashboard, no hosted service, no database.

## Roadmap (not in 0.1)

Chunking and truncation hooks, compression hooks, LLM-assisted planning (opt-in), reranker
adapters, framework examples (LangGraph, CrewAI), JSON/OpenTelemetry trace export, a larger
public benchmark. Issues and PRs welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Apache-2.0. See [LICENSE](LICENSE).
