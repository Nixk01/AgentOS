"""Core data contracts shared by every AgentOS module.

These models are the public schema. They are versioned with the package: expect additive
changes only within 0.x minor releases wherever possible.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Stage = Literal["source", "policy", "assembly", "optimizer"]
Action = Literal["denied", "redacted", "deduplicated", "selected", "rejected", "error", "skipped"]


class ContextItem(BaseModel):
    """One normalized piece of candidate context.

    ``score`` is the source's relevance estimate in [0, 1]. Sources that cannot provide one
    may leave it ``None``; the optimizer then falls back to lexical overlap with the query.
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    content: str
    source: str
    labels: set[str] = Field(default_factory=set)
    timestamp: datetime | None = None
    score: float | None = Field(default=None, ge=0.0, le=1.0)
    reliability: float = Field(default=0.5, ge=0.0, le=1.0)
    pinned: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("timestamp")
    @classmethod
    def _utc(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class ContextPlan(BaseModel):
    """What the planner decided about the task. Advisory: it never overrides policy."""

    model_config = ConfigDict(extra="forbid")

    task_type: str = "general"
    preferred_sources: list[str] = Field(default_factory=list)
    recency_weight: float = Field(default=0.2, ge=0.0, le=1.0)
    token_budget: int | None = None
    notes: list[str] = Field(default_factory=list)


class Decision(BaseModel):
    """One entry in the decision trace."""

    model_config = ConfigDict(extra="forbid")

    stage: Stage
    action: Action
    item_id: str | None = None
    source: str | None = None
    rule: str | None = None
    reason: str = ""


class Metrics(BaseModel):
    """Measurements for one ``prepare_context`` call."""

    model_config = ConfigDict(extra="forbid")

    token_budget: int
    candidate_count: int = 0
    candidate_tokens: int = 0
    final_count: int = 0
    final_tokens: int = 0
    token_reduction_pct: float = 0.0
    denied_count: int = 0
    redacted_count: int = 0
    duplicate_count: int = 0
    rejected_count: int = 0
    source_errors: int = 0
    latency_ms: dict[str, float] = Field(default_factory=dict)


class ContextResult(BaseModel):
    """The prepared context plus everything needed to audit how it was produced."""

    model_config = ConfigDict(extra="forbid")

    context: str
    items: list[ContextItem]
    plan: ContextPlan
    policies: list[str] = Field(default_factory=list)
    decisions: list[Decision] = Field(default_factory=list)
    metrics: Metrics
    warnings: list[str] = Field(default_factory=list)

    @property
    def provenance(self) -> list[dict[str, Any]]:
        """Where each delivered item came from."""
        return [
            {
                "id": i.id,
                "source": i.source,
                "timestamp": i.timestamp.isoformat() if i.timestamp else None,
            }
            for i in self.items
        ]

    def decisions_for(self, action: Action) -> list[Decision]:
        """All trace entries with the given action."""
        return [d for d in self.decisions if d.action == action]

    def explain(self, max_lines: int = 40) -> str:
        """A short human-readable account of what happened and why."""
        m = self.metrics
        lines = [
            f"task_type={self.plan.task_type} policies={self.policies or ['<none>']}",
            f"candidates: {m.candidate_count} items / {m.candidate_tokens} tokens",
            f"delivered : {m.final_count} items / {m.final_tokens} tokens "
            f"(budget {m.token_budget}, {m.token_reduction_pct:.1f}% fewer tokens)",
            f"denied={m.denied_count} redacted={m.redacted_count} "
            f"duplicates={m.duplicate_count} rejected={m.rejected_count} "
            f"source_errors={m.source_errors}",
        ]
        for w in self.warnings:
            lines.append(f"warning: {w}")
        for d in self.decisions:
            if d.action == "selected":
                continue
            where = f"{d.source}/{d.item_id}" if d.item_id else (d.source or "-")
            lines.append(f"  [{d.stage}] {d.action} {where}: {d.reason}")
        if len(lines) > max_lines:
            hidden = len(lines) - max_lines
            lines = [*lines[:max_lines], f"  ... {hidden} more lines (see result.decisions)"]
        return "\n".join(lines)
