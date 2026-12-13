# Architecture

```
query + sources + policy
        |
   planner            task_type, preferred sources, recency weight        (rules, no LLM)
        |
   resolve policy     matching policies merged; none match -> error
        |
   skip denied sources
        |
   retrieve           each source; failures traced, not fatal (strict=True raises)
        |
   policy per item    deny / redact / allow; errors deny
        |
   dedupe             exact duplicates (case and whitespace insensitive)
        |
   optimize           pinned first, then greedy by score with redundancy penalty, hard budget
        |
   render             "[n] source=... time=..." blocks
        |
   re-check policy    PolicyViolationError if anything denied slipped through
        |
ContextResult: context, items, decisions (trace), metrics, warnings
```

AgentOS prepares context. Your code calls the LLM.

## Modules

| module | role |
|---|---|
| `models` | `ContextItem`, `ContextPlan`, `Decision`, `Metrics`, `ContextResult` (the data contracts) |
| `sources` | `ContextSource`, `InMemorySource` (BM25), `CallableSource` |
| `planner` | `RuleBasedPlanner`, `TaskRule` |
| `policy` | `ContextPolicy`, `load_policy`, merge and evaluation |
| `assembly` | exact-duplicate removal |
| `optimizer` | `BudgetOptimizer` |
| `render` | text rendering |
| `core` | `AgentOS`, sync and async pipeline |
| `adapters` | message shapes for OpenAI-style and Anthropic APIs (no SDK imports) |
| `eval` | benchmark datasets and harness |

## Scoring

`score = 0.6 * relevance + plan.recency_weight * recency + 0.1 * reliability`

* relevance: the source's `score` in [0, 1], or term overlap with the query when absent
* recency: `0.5 ** (age_days / 30)`; 0.5 when there is no timestamp
* the planner raises the recency weight for incident-style queries
* each pick is reduced by `mmr_lambda * max_jaccard_similarity` to what is already selected

Scores from different sources are not calibrated against each other. `InMemorySource` normalizes
per query. If you plug in a vector store, supply calibrated scores in [0, 1].

## Token counting

The default is `ceil(chars / 4)`, an estimate that can be off by 25% or more. Pass a real
tokenizer to `AgentOS(tokenizer=...)` when the budget is a hard limit.

## Extension points

* `ContextSource`: implement `retrieve` (and optionally `aretrieve`).
* `RuleBasedPlanner(rules=[TaskRule(...)])`: add task types and keywords.
* `BudgetOptimizer(...)`: change weights, redundancy penalty, minimum relevance, ordering, or
  subclass `select`. Policy runs outside the optimizer, so a custom optimizer cannot widen access.


## Release hardening notes

* `token_budget` and `retrieve_limit` must be positive integers (booleans are rejected).
* A per-call token budget of `None` selects the AgentOS default; zero is not treated as missing.
* The orchestration layer enforces the configured per-source candidate cap even if an adapter
  returns more items than requested.
* Provider helpers JSON-encode retrieved context and provide explicit untrusted-data guidance.
  This is a mitigation, not a complete prompt-injection defense.
* Source and policy exception details are omitted from decision traces to reduce accidental
  disclosure of credentials or connection strings.
