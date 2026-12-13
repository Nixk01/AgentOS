from __future__ import annotations

import random
from datetime import timedelta

import pytest

from agentos import BudgetOptimizer, ContextItem, ContextPlan
from agentos.assembly import dedupe
from conftest import NOW

PLAN = ContextPlan()


def mk(i, content, **kw) -> ContextItem:
    return ContextItem(id=str(i), content=content, source="s", **kw)


def cost(it: ContextItem) -> int:
    return len(it.content.split())


def select(items, budget, query="payment api error", opt=None, plan=PLAN):
    return (opt or BudgetOptimizer()).select(items, query, plan, budget, cost, NOW)


def test_budget_is_never_exceeded_on_random_inputs():
    rng = random.Random(3)
    for trial in range(60):
        items = [
            mk(
                i,
                " ".join(["payment"] * rng.randint(1, 30)),
                score=rng.random(),
                pinned=rng.random() < 0.1,
            )
            for i in range(rng.randint(1, 25))
        ]
        budget = rng.randint(1, 80)
        chosen, _ = select(items, budget)
        assert sum(cost(i) for i in chosen) <= budget, trial


def test_pinned_items_are_selected_first_even_with_low_score():
    items = [
        mk(1, "payment api error today", score=0.9),
        mk(2, "policy notice", score=0.0, pinned=True),
    ]
    chosen, _ = select(items, budget=10)
    assert chosen[0].id == "2"


def test_pinned_item_too_large_is_rejected_with_reason():
    items = [mk(1, "word " * 50, pinned=True, score=0.5)]
    chosen, decisions = select(items, budget=10)
    assert chosen == []
    assert "does not fit" in decisions[0].reason


def test_small_items_fill_space_left_by_a_large_one():
    items = [
        mk(1, "payment " * 20, score=0.95),  # best score but 20 tokens: cannot fit
        mk(2, "payment api error", score=0.5),
        mk(3, "api error again maybe", score=0.4),
    ]
    chosen, decisions = select(items, budget=9)
    assert {i.id for i in chosen} == {"2", "3"}
    assert any(d.item_id == "1" and "exceeds remaining budget" in d.reason for d in decisions)


def test_redundancy_penalty_prefers_diverse_items():
    near_dup = "payment api timeout error on gateway after release"
    items = [
        mk(1, near_dup, score=0.9),
        mk(2, near_dup + " again", score=0.89),
        mk(3, "database connection pool exhausted payment error", score=0.7),
    ]
    chosen, _ = select(
        items, budget=len(near_dup.split()) * 2 + 2, opt=BudgetOptimizer(mmr_lambda=0.8)
    )
    ids = [i.id for i in chosen]
    assert "1" in ids and "3" in ids and "2" not in ids


def test_unscored_items_fall_back_to_lexical_overlap():
    items = [mk(1, "completely unrelated words here"), mk(2, "payment api error details")]
    chosen, decisions = select(items, budget=50)
    assert [i.id for i in chosen] == ["2"]
    assert any("below minimum" in d.reason for d in decisions)


def test_recency_weight_changes_ranking():
    old = mk(1, "payment api error", score=0.8, timestamp=NOW - timedelta(days=300))
    new = mk(2, "payment api error", score=0.7, timestamp=NOW - timedelta(days=1))
    low = select([old, new], 3, plan=ContextPlan(recency_weight=0.0))[0]
    high = select([old, new], 3, plan=ContextPlan(recency_weight=1.0))[0]
    assert low[0].id == "1" and high[0].id == "2"


def test_chronological_order():
    a = mk(1, "payment api", score=0.9, timestamp=NOW - timedelta(days=5))
    b = mk(2, "payment error", score=0.5, timestamp=NOW - timedelta(days=9))
    chosen, _ = select([a, b], 10, opt=BudgetOptimizer(order="chronological"))
    assert [i.id for i in chosen] == ["2", "1"]


def test_every_item_gets_a_decision():
    items = [mk(i, "payment api error " * (i + 1), score=0.5) for i in range(6)]
    chosen, decisions = select(items, budget=12)
    assert len(decisions) == len(items)
    assert sum(d.action == "selected" for d in decisions) == len(chosen)


# ---- dedupe


def test_dedupe_ignores_case_and_whitespace_and_keeps_best():
    a = mk(1, "Disk  full on node-1", score=0.2)
    b = mk(2, "disk full on NODE-1", score=0.9)
    c = mk(3, "something else")
    kept, decisions = dedupe([a, b, c])
    assert [i.id for i in kept] == ["2", "3"]
    assert decisions[0].action == "deduplicated" and decisions[0].item_id == "1"


def test_dedupe_tie_prefers_newer_timestamp():
    a = mk(1, "same", timestamp=NOW - timedelta(days=3))
    b = mk(2, "same", timestamp=NOW - timedelta(days=1))
    kept, _ = dedupe([a, b])
    assert kept[0].id == "2"


@pytest.mark.parametrize("bad", [-0.1, 1.5])
def test_item_score_is_validated(bad):
    with pytest.raises(ValueError):
        mk(1, "x", score=bad)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"half_life_days": 0},
        {"half_life_days": -1},
        {"half_life_days": float("inf")},
        {"relevance_weight": -0.1},
        {"reliability_weight": -0.1},
        {"mmr_lambda": -0.1},
        {"mmr_lambda": 1.1},
        {"min_relevance": -0.1},
        {"min_relevance": 1.1},
        {"order": "random"},
        {"relevance_weight": float("nan")},
        {"mmr_lambda": True},
    ],
)
def test_optimizer_rejects_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        BudgetOptimizer(**kwargs)


def test_optimizer_accepts_boundary_configuration():
    optimizer = BudgetOptimizer(
        relevance_weight=0,
        reliability_weight=0,
        mmr_lambda=0,
        min_relevance=0,
        half_life_days=0.001,
        order="chronological",
    )
    assert optimizer.order == "chronological"


def test_optimizer_handles_naive_now_and_future_timestamps():
    from datetime import datetime

    future = mk(1, "payment api error", score=0.9, timestamp=NOW + timedelta(days=10))
    naive_now = datetime(2026, 12, 1, 9, 0)
    opt = BudgetOptimizer()
    assert opt.recency(future, NOW) == 1.0
    chosen, _ = opt.select([future], "payment", PLAN, 100, cost, naive_now)
    assert [i.id for i in chosen] == ["1"]


def test_optimizer_zero_budget_selects_nothing():
    chosen, decisions = select([mk(1, "payment api", score=0.9)], budget=0)
    assert chosen == []
    assert decisions[0].action == "rejected"


def test_callable_source_bounds_generator_output():
    from agentos import CallableSource

    produced = 0

    def infinite(query, limit):
        nonlocal produced
        while True:
            produced += 1
            yield {"id": str(produced), "content": "payment api"}

    src = CallableSource("inf", infinite)
    items = src.retrieve("payment", limit=3)
    assert len(items) == 3
    assert produced == 3
