"""Compare a naive baseline pipeline with AgentOS on identical tasks and budgets.

What this measures, honestly: *context-level* quality. Does the delivered context contain the
facts the task needs (coverage), does it contain things that must never be delivered (leaks),
and how many tokens and milliseconds does that cost? It does **not** run an LLM, so it cannot
tell you whether the final answer was correct. Pair it with your own end-to-end evals.

The baseline is intentionally ordinary: query every source with the same retriever and limit,
sort by retrieval score, and concatenate until the budget is full. No policy, no dedupe.
"""

from __future__ import annotations

import statistics
import time
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from ..core import AgentOS
from ..models import ContextItem
from ..render import Style, render_item, render_items
from ..tokens import Tokenizer, approx_tokens
from .datasets import REFERENCE_NOW, EvalTask, default_tasks


@dataclass
class RunMetrics:
    coverage: float
    leaks: int
    tokens: int
    latency_ms: float
    items: int


@dataclass
class TaskComparison:
    task: str
    budget: int
    baseline: RunMetrics
    agentos: RunMetrics


@dataclass
class Report:
    comparisons: list[TaskComparison] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"comparisons": [asdict(c) for c in self.comparisons]}

    def to_markdown(self) -> str:
        head = (
            "| task | budget | pipeline | coverage | leaks | tokens | items | latency ms |\n"
            "|---|---:|---|---:|---:|---:|---:|---:|\n"
        )
        rows = []
        for c in self.comparisons:
            for label, m in (("baseline", c.baseline), ("agentos", c.agentos)):
                rows.append(
                    f"| {c.task} | {c.budget} | {label} | {m.coverage:.0%} | {m.leaks} | "
                    f"{m.tokens} | {m.items} | {m.latency_ms:.1f} |"
                )
        return head + "\n".join(rows) + "\n"


def _score(text: str, task: EvalTask) -> tuple[float, int]:
    low = text.lower()
    found = sum(1 for r in task.required if r.lower() in low)
    coverage = found / len(task.required) if task.required else 1.0
    leaks = sum(1 for f in task.forbidden if f.lower() in low)
    return coverage, leaks


def run_baseline(
    task: EvalTask,
    budget: int,
    *,
    retrieve_limit: int = 20,
    style: Style = "tagged",
    tokenizer: Tokenizer = approx_tokens,
) -> tuple[str, int, int]:
    """Return (context, tokens, item_count) for the naive pipeline."""
    pool: list[ContextItem] = []
    for src in task.sources:
        pool.extend(src.retrieve(task.query, limit=retrieve_limit))
    pool.sort(key=lambda it: -(it.score or 0.0))
    chosen: list[ContextItem] = []
    used = 0
    for it in pool:
        cost = tokenizer(render_item(it, len(chosen) + 1, style))
        if used + cost > budget:
            break
        chosen.append(it)
        used += cost
    return render_items(chosen, style), used, len(chosen)


def _median_ms(fn: Any, repeats: int) -> float:
    times = []
    for _ in range(repeats):
        t = time.perf_counter()
        fn()
        times.append((time.perf_counter() - t) * 1000)
    return statistics.median(times)


def compare(
    tasks: Sequence[EvalTask] | None = None,
    budgets: Sequence[int] = (150, 300, 600),
    *,
    repeats: int = 5,
    retrieve_limit: int = 20,
) -> Report:
    """Run baseline and AgentOS for every task and budget."""
    report = Report()
    for task in tasks if tasks is not None else default_tasks():
        for budget in budgets:
            agent = AgentOS(budget, retrieve_limit=retrieve_limit, clock=lambda: REFERENCE_NOW)

            b_ctx, b_tokens, b_items = run_baseline(task, budget, retrieve_limit=retrieve_limit)
            b_cov, b_leaks = _score(b_ctx, task)
            b_ms = _median_ms(
                lambda t=task, b=budget: run_baseline(t, b, retrieve_limit=retrieve_limit), repeats
            )

            def go(t: EvalTask = task, a: AgentOS = agent) -> Any:
                return a.prepare_context(t.query, t.sources, t.policy, task_type=t.task_type)

            result = go()
            a_cov, a_leaks = _score(result.context, task)
            a_ms = _median_ms(go, repeats)

            report.comparisons.append(
                TaskComparison(
                    task=task.name,
                    budget=budget,
                    baseline=RunMetrics(b_cov, b_leaks, b_tokens, round(b_ms, 2), b_items),
                    agentos=RunMetrics(
                        a_cov,
                        a_leaks,
                        result.metrics.final_tokens,
                        round(a_ms, 2),
                        result.metrics.final_count,
                    ),
                )
            )
    return report
