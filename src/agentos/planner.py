"""Rule-based context planner.

Deterministic and free: no model call, no network. The plan is advisory. It tells the
optimizer how much to weight recency and tells the pipeline which sources to prefer, but it can
never widen what a policy allows.
"""

from __future__ import annotations

import fnmatch
import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from .models import ContextPlan
from .sources import ContextSource


@dataclass(frozen=True)
class TaskRule:
    """Maps query keywords to a task type and planning hints."""

    task_type: str
    keywords: tuple[str, ...]
    preferred_sources: tuple[str, ...] = ()  # globs matched against source names or tags
    recency_weight: float = 0.2


DEFAULT_RULES: tuple[TaskRule, ...] = (
    TaskRule(
        "incident_investigation",
        (
            "crash",
            "error",
            "errors",
            "fail",
            "failed",
            "failing",
            "outage",
            "incident",
            "exception",
            "regression",
            "deploy",
            "deployment",
            "release",
            "timeout",
            "500",
        ),
        preferred_sources=("*log*", "*deploy*", "*incident*", "*error*"),
        recency_weight=0.45,
    ),
    TaskRule(
        "customer_support",
        ("refund", "customer", "ticket", "order", "invoice", "subscription", "billing"),
        preferred_sources=("*ticket*", "*support*", "*crm*", "*faq*"),
        recency_weight=0.3,
    ),
    TaskRule(
        "how_to",
        ("how do i", "how to", "configure", "install", "setup", "set up", "tutorial", "guide"),
        preferred_sources=("*doc*", "*guide*", "*wiki*", "*readme*"),
        recency_weight=0.1,
    ),
)


@dataclass
class RuleBasedPlanner:
    """Classify the query with keyword rules and derive a :class:`ContextPlan`."""

    rules: Sequence[TaskRule] = field(default_factory=lambda: DEFAULT_RULES)
    default_task_type: str = "general"
    default_recency_weight: float = 0.2

    def classify(self, query: str) -> TaskRule | None:
        """Return the rule with the most keyword hits (first rule wins ties), or ``None``."""
        text = query.lower()
        best: tuple[int, TaskRule] | None = None
        for rule in self.rules:
            hits = sum(
                1
                for kw in rule.keywords
                if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", text)
            )
            if hits and (best is None or hits > best[0]):
                best = (hits, rule)
        return best[1] if best else None

    def plan(
        self,
        query: str,
        sources: Sequence[ContextSource],
        *,
        task_type: str | None = None,
        token_budget: int | None = None,
    ) -> ContextPlan:
        """Build a plan. An explicit ``task_type`` skips classification."""
        rule = None
        if task_type is None:
            rule = self.classify(query)
            task_type = rule.task_type if rule else self.default_task_type
        else:
            rule = next((r for r in self.rules if r.task_type == task_type), None)

        notes: list[str] = []
        preferred: list[str] = []
        if rule and rule.preferred_sources:
            for src in sources:
                if any(
                    fnmatch.fnmatchcase(src.name, g)
                    or any(fnmatch.fnmatchcase(t, g) for t in src.tags)
                    for g in rule.preferred_sources
                ):
                    preferred.append(src.name)
            if not preferred:
                notes.append("no registered source matched the preferred source patterns")
        return ContextPlan(
            task_type=task_type,
            preferred_sources=preferred,
            recency_weight=rule.recency_weight if rule else self.default_recency_weight,
            token_budget=token_budget,
            notes=notes,
        )
