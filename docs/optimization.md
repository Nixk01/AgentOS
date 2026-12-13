# Optimization & Token Budgeting

`BudgetOptimizer` selects which permitted, deduplicated items fit inside the effective token budget.

## Scoring Formula

For each candidate item:

```text
base_score = relevance_weight * relevance
           + plan.recency_weight * recency
           + reliability_weight * item.reliability
```

- **`relevance`**: `item.score` (in `[0, 1]`) if provided, else lexical overlap `|query_terms ∩ item_terms| / |query_terms|`.
- **`recency`**: `0.5 ** (age_days / half_life_days)` (`0.5` when `timestamp` is `None`; `1.0` for future timestamps).
- **`reliability`**: `item.reliability` (default `0.5`).

## Selection Algorithm

1. **Pinned items first** (`item.pinned=True`), highest `base_score` first, if they fit in remaining budget.
2. **Minimum relevance filter**: non-pinned items with `relevance < min_relevance` are rejected.
3. **Greedy MMR loop**: while items fit in `remaining`, pick the item maximizing:
   `base_score - mmr_lambda * max_jaccard_similarity(item, selected)`
   Items exceeding `remaining` are skipped so smaller relevant items can still fit.
4. **Final ordering**: `"relevance"` (pinned first, then highest `base_score`) or `"chronological"` (oldest first, undated last).
5. **Hard cap**: `AgentOS` re-checks rendered per-item token costs and trims if positional `[n]` headers exceed budget.

## Configuration

```python
from agentos import AgentOS, BudgetOptimizer

opt = BudgetOptimizer(
    relevance_weight=0.6,
    reliability_weight=0.1,
    mmr_lambda=0.3,
    min_relevance=0.01,
    half_life_days=30.0,
    order="relevance",
)
agent = AgentOS(token_budget=1500, optimizer=opt)
```

All numeric parameters reject `bool`, `NaN`, and `inf`. `mmr_lambda` and `min_relevance` must be in `[0, 1]`; `half_life_days` must be `> 0`.
