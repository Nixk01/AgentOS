"""Budget optimizer: pick the most useful permitted items that fit the token budget.

Strategy (deliberately simple and explainable):

1. Pinned items go first, best score first, if they fit.
2. The rest are chosen greedily by score. Each step subtracts a redundancy penalty
   (maximal-marginal-relevance style) for similarity to what is already selected.
3. An item that does not fit the remaining budget is skipped, so smaller items can still fit.
4. Selected items are ordered for the prompt (most relevant first by default).

The budget is a hard cap on the sum of per-item rendered costs. The optimizer never sees
anything policy has denied.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

from .models import ContextItem, ContextPlan, Decision
from .tokens import jaccard, words


@dataclass
class BudgetOptimizer:
    relevance_weight: float = 0.6
    reliability_weight: float = 0.1
    mmr_lambda: float = 0.3
    min_relevance: float = 0.01
    half_life_days: float = 30.0
    order: Literal["relevance", "chronological"] = "relevance"

    def __post_init__(self) -> None:
        """Reject invalid scoring configuration before it can affect selection."""
        numeric = {
            "relevance_weight": self.relevance_weight,
            "reliability_weight": self.reliability_weight,
            "mmr_lambda": self.mmr_lambda,
            "min_relevance": self.min_relevance,
            "half_life_days": self.half_life_days,
        }
        for name, value in numeric.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{name} must be a finite number")
            if not math.isfinite(value):
                raise ValueError(f"{name} must be a finite number")
        if self.relevance_weight < 0:
            raise ValueError("relevance_weight must be non-negative")
        if self.reliability_weight < 0:
            raise ValueError("reliability_weight must be non-negative")
        if not 0 <= self.mmr_lambda <= 1:
            raise ValueError("mmr_lambda must be between 0 and 1")
        if not 0 <= self.min_relevance <= 1:
            raise ValueError("min_relevance must be between 0 and 1")
        if self.half_life_days <= 0:
            raise ValueError("half_life_days must be greater than zero")
        if self.order not in ("relevance", "chronological"):
            raise ValueError("order must be 'relevance' or 'chronological'")

    def relevance(self, item: ContextItem, query_terms: set[str]) -> float:
        """Source score if present, else the fraction of query terms found in the item."""
        if item.score is not None:
            return item.score
        if not query_terms:
            return 0.0
        return len(query_terms & set(words(item.content))) / len(query_terms)

    def recency(self, item: ContextItem, now: datetime) -> float:
        """Exponential decay by age; items without a timestamp get a neutral 0.5."""
        if item.timestamp is None:
            return 0.5
        age_days = max(0.0, (now - item.timestamp).total_seconds() / 86400)
        return math.pow(0.5, age_days / self.half_life_days)

    def base_score(
        self, item: ContextItem, query_terms: set[str], plan: ContextPlan, now: datetime
    ) -> float:
        return (
            self.relevance_weight * self.relevance(item, query_terms)
            + plan.recency_weight * self.recency(item, now)
            + self.reliability_weight * item.reliability
        )

    def select(
        self,
        items: Sequence[ContextItem],
        query: str,
        plan: ContextPlan,
        budget: int,
        cost_fn: Callable[[ContextItem], int],
        now: datetime | None = None,
    ) -> tuple[list[ContextItem], list[Decision]]:
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        q_terms = set(words(query))
        decisions: list[Decision] = []
        term_sets = {id(it): set(words(it.content)) for it in items}
        base = {id(it): self.base_score(it, q_terms, plan, now) for it in items}
        cost = {id(it): cost_fn(it) for it in items}

        def reject(it: ContextItem, reason: str) -> None:
            decisions.append(
                Decision(
                    stage="optimizer",
                    action="rejected",
                    item_id=it.id,
                    source=it.source,
                    reason=reason,
                )
            )

        selected: list[ContextItem] = []
        remaining = budget

        pinned = sorted((it for it in items if it.pinned), key=lambda it: -base[id(it)])
        for it in pinned:
            if cost[id(it)] <= remaining:
                selected.append(it)
                remaining -= cost[id(it)]
                decisions.append(self._selected(it, "pinned"))
            else:
                reject(it, f"pinned item ({cost[id(it)]} tokens) does not fit remaining budget")

        pool: list[ContextItem] = []
        for it in items:
            if it.pinned:
                continue
            rel = self.relevance(it, q_terms)
            if rel < self.min_relevance:
                reject(it, f"relevance {rel:.4f} below minimum {self.min_relevance:g}")
            else:
                pool.append(it)

        while pool:
            fitting = [it for it in pool if cost[id(it)] <= remaining]
            for it in pool:
                if cost[id(it)] > remaining:
                    reject(it, f"{cost[id(it)]} tokens exceeds remaining budget ({remaining})")
            pool = fitting
            if not pool:
                break

            def adjusted(it: ContextItem) -> float:
                sim = max(
                    (jaccard(term_sets[id(it)], term_sets[id(s)]) for s in selected), default=0.0
                )
                return base[id(it)] - self.mmr_lambda * sim

            best = max(pool, key=lambda it: (adjusted(it), -pool.index(it)))
            score = adjusted(best)
            pool.remove(best)
            selected.append(best)
            remaining -= cost[id(best)]
            decisions.append(self._selected(best, f"score={score:.2f}"))

        if self.order == "chronological":
            far_future = datetime.max.replace(tzinfo=timezone.utc)
            selected.sort(key=lambda it: it.timestamp or far_future)
        else:
            selected.sort(key=lambda it: (not it.pinned, -base[id(it)]))
        return selected, decisions

    @staticmethod
    def _selected(it: ContextItem, reason: str) -> Decision:
        return Decision(
            stage="optimizer", action="selected", item_id=it.id, source=it.source, reason=reason
        )
