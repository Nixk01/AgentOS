# API Reference

Every public symbol exported by `agentos` (`agentos.__all__`) is documented below.

---

## Orchestration

### `AgentOS`

```python
AgentOS(
    token_budget: int = 4000,
    *,
    planner: RuleBasedPlanner | None = None,
    optimizer: BudgetOptimizer | None = None,
    tokenizer: Tokenizer | None = None,
    style: Literal["tagged", "plain"] = "tagged",
    strict: bool = False,
    on_no_policy_match: Literal["raise", "deny", "allow"] = "raise",
    retrieve_limit: int = 20,
    clock: Callable[[], datetime] | None = None,
)
```

* **Parameters:**
  * `token_budget`: Positive integer default token cap. Raises `ValueError` on `bool`, non-int, or `<= 0`.
  * `planner`: Task classifier. Defaults to `RuleBasedPlanner()`.
  * `optimizer`: Budget selector. Defaults to `BudgetOptimizer()`.
  * `tokenizer`: `Callable[[str], int]`. Defaults to `approx_tokens` (`ceil(chars / 4)`).
  * `style`: `"tagged"` (`[n] source=... time=...`) or `"plain"`.
  * `strict`: If `True`, failing/malformed sources raise `SourceError` instead of being traced and skipped.
  * `on_no_policy_match`: Behavior when policies are passed but none match `task_type`: `"raise"` (fail closed), `"deny"` (empty context), or `"allow"`.
  * `retrieve_limit`: Positive integer max items materialized per source. Raises `ValueError` on `bool`, non-int, or `<= 0`.
  * `clock`: Optional UTC clock function (useful for deterministic tests).

#### `AgentOS.prepare_context` / `AgentOS.aprepare_context`

```python
prepare_context(
    query: str,
    sources: Sequence[ContextSource],
    policy: ContextPolicy | Sequence[ContextPolicy] | None = None,
    *,
    task_type: str | None = None,
    token_budget: int | None = None,
) -> ContextResult
```

`aprepare_context` has the exact same signature (`async def`) and queries permitted sources concurrently via `asyncio.gather`.

* **Raises:** `ValueError` (duplicate source names or invalid per-call `token_budget`), `PolicyError` (no matching policy when `on_no_policy_match="raise"`), `SourceError` (source failure when `strict=True`), `PolicyViolationError` (defense-in-depth re-check failure).

---

## Policies

### `ContextPolicy`

Pydantic model (`extra="forbid"`):

* `name: str`
* `when: dict[str, str | list[str]] = {}` (only `"task_type"` supported)
* `allow_sources: list[str] = []` (globs)
* `deny_sources: list[str] = []` (globs)
* `allow_labels: list[str] = []` (globs)
* `deny_labels: list[str] = []` (globs)
* `deny_patterns: list[str] = []` (regexes)
* `redact_patterns: list[str] = []` (regexes replaced with `"[REDACTED]"`)
* `max_age_days: float | None = None` (`> 0`, rejects `bool` and `NaN`/`inf`)
* `max_context_tokens: int | None = None` (`> 0`, rejects `bool` and non-int)

### `load_policy(path: str | Path) -> list[ContextPolicy]`

Loads `.json` or `.yaml`/`.yml` (requires `agentos-context[yaml]`). Accepts `{"policies": [...]}`, a list, or a single policy dict. Raises `PolicyError` on invalid syntax, empty lists, or schema errors.

### `SECRET_PATTERNS: list[str]`

Best-effort list of regex patterns matching common AWS keys, private keys, GitHub tokens, `sk-...` keys, Bearer tokens, and `api_key`/`password`/`secret`/`token` assignments.

---

## Sources

### `ContextSource`

Abstract base class: `ContextSource(name: str, tags: Iterable[str] = ())`.
* `retrieve(self, query: str, *, limit: int = 20) -> list[ContextItem]` (abstract)
* `async def aretrieve(self, query: str, *, limit: int = 20) -> list[ContextItem]` (defaults to `asyncio.to_thread`)

### `InMemorySource`

`InMemorySource(name: str, tags: Iterable[str] = (), *, k1: float = 1.5, b: float = 0.75)`
* `add(content, *, id=None, labels=(), timestamp=None, reliability=0.5, pinned=False, metadata=None) -> ContextItem`
* `add_item(item: ContextItem) -> None`
* `extend(items: Iterable[ContextItem]) -> None`
* `retrieve(query: str, *, limit: int = 20) -> list[ContextItem]` (BM25 normalized to `[0, 1]`)

### `CallableSource`

`CallableSource(name: str, fn: Callable[[str, int], Sequence[ContextItem | dict[str, Any]]], tags: Iterable[str] = ())`

---

## Planning & Optimization

### `TaskRule`

`@dataclass(frozen=True)`: `TaskRule(task_type: str, keywords: tuple[str, ...], preferred_sources: tuple[str, ...] = (), recency_weight: float = 0.2)`

### `RuleBasedPlanner`

`@dataclass`: `RuleBasedPlanner(rules: Sequence[TaskRule] = DEFAULT_RULES, default_task_type: str = "general", default_recency_weight: float = 0.2)`
* `classify(query: str) -> TaskRule | None`
* `plan(query: str, sources: Sequence[ContextSource], *, task_type: str | None = None, token_budget: int | None = None) -> ContextPlan`

### `BudgetOptimizer`

`@dataclass`: `BudgetOptimizer(relevance_weight: float = 0.6, reliability_weight: float = 0.1, mmr_lambda: float = 0.3, min_relevance: float = 0.01, half_life_days: float = 30.0, order: Literal["relevance", "chronological"] = "relevance")`
* `select(items, query, plan, budget, cost_fn, now=None) -> tuple[list[ContextItem], list[Decision]]`

---

## Data Models

* `ContextItem`: `id`, `content`, `source`, `labels: set[str]`, `timestamp: datetime | None` (UTC-normalized), `score: float | None` (`[0, 1]`), `reliability: float = 0.5` (`[0, 1]`), `pinned: bool = False`, `metadata: dict[str, Any]`
* `ContextPlan`: `task_type`, `preferred_sources`, `recency_weight`, `token_budget`, `notes`
* `Decision`: `stage` (`"source" | "policy" | "assembly" | "optimizer"`), `action` (`"denied" | "redacted" | "deduplicated" | "selected" | "rejected" | "error" | "skipped"`), `item_id`, `source`, `rule`, `reason`
* `Metrics`: `token_budget`, `candidate_count`, `candidate_tokens`, `final_count`, `final_tokens`, `token_reduction_pct`, `denied_count`, `redacted_count`, `duplicate_count`, `rejected_count`, `source_errors`, `latency_ms`
* `ContextResult`: `context`, `items`, `plan`, `policies`, `decisions`, `metrics`, `warnings`, `.provenance`, `.decisions_for(action)`, `.explain(max_lines=40)`

---

## Adapters

* `to_prompt(result: ContextResult, query: str) -> str`
* `to_openai_messages(result: ContextResult, query: str, system: str = DEFAULT_SYSTEM) -> list[dict[str, str]]`
* `to_anthropic_kwargs(result: ContextResult, query: str, system: str = DEFAULT_SYSTEM) -> dict[str, Any]`

---

## Exceptions & Version

* `AgentOSError(Exception)` — base exception
* `PolicyError(AgentOSError)` — invalid policy or no matching policy
* `PolicyViolationError(AgentOSError)` — denied item reached final selection
* `SourceError(AgentOSError)` — source failure when `strict=True`
* `__version__` — `"0.1.0"`
