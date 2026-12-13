"""The public entry point: :class:`AgentOS`.

Pipeline for one call::

    plan -> skip denied sources -> retrieve -> policy (per item) -> dedupe -> optimize
         -> render -> final policy re-check -> result with metrics and decision trace

AgentOS prepares context. It never calls an LLM; your application does that.
"""

from __future__ import annotations

import asyncio
from itertools import islice
import time
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from typing import Any, Literal

from .assembly import dedupe
from .errors import PolicyViolationError, SourceError
from .models import ContextItem, ContextPlan, ContextResult, Decision, Metrics
from .optimizer import BudgetOptimizer
from .planner import RuleBasedPlanner
from .policy import ContextPolicy, EffectivePolicy, resolve_policy
from .render import Style, render_item, render_items
from .sources import ContextSource
from .tokens import Tokenizer, approx_tokens

PolicyArg = ContextPolicy | Sequence[ContextPolicy] | None


def _ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 3)


class AgentOS:
    """Prepare policy-checked, budget-fitted context for a query.

    Args:
        token_budget: Default maximum tokens of delivered context. A policy's
            ``max_context_tokens`` can only lower it.
        planner: Task planner. Defaults to :class:`RuleBasedPlanner`.
        optimizer: Item selector. Defaults to :class:`BudgetOptimizer`.
        tokenizer: ``text -> token count``. Defaults to a ~4 chars/token estimate.
        style: ``"tagged"`` (source/time headers) or ``"plain"`` rendering.
        strict: If true, a failing source raises :class:`SourceError` instead of being
            recorded in the trace and skipped.
        on_no_policy_match: What to do when policies are given but none match the task:
            ``"raise"`` (default, fail closed), ``"deny"`` or ``"allow"``.
        retrieve_limit: Max candidates requested from each source.
    """

    def __init__(
        self,
        token_budget: int = 4000,
        *,
        planner: RuleBasedPlanner | None = None,
        optimizer: BudgetOptimizer | None = None,
        tokenizer: Tokenizer | None = None,
        style: Style = "tagged",
        strict: bool = False,
        on_no_policy_match: Literal["raise", "deny", "allow"] = "raise",
        retrieve_limit: int = 20,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if isinstance(token_budget, bool) or not isinstance(token_budget, int) or token_budget <= 0:
            raise ValueError("token_budget must be a positive integer")
        if (
            isinstance(retrieve_limit, bool)
            or not isinstance(retrieve_limit, int)
            or retrieve_limit <= 0
        ):
            raise ValueError("retrieve_limit must be a positive integer")
        if style not in ("tagged", "plain"):
            raise ValueError("style must be 'tagged' or 'plain'")
        if on_no_policy_match not in ("raise", "deny", "allow"):
            raise ValueError("on_no_policy_match must be 'raise', 'deny' or 'allow'")
        self.token_budget = token_budget
        self.planner = planner or RuleBasedPlanner()
        self.optimizer = optimizer or BudgetOptimizer()
        self.tokenizer: Tokenizer = tokenizer or approx_tokens
        self.style: Style = style
        self.strict = strict
        self.on_no_policy_match = on_no_policy_match
        self.retrieve_limit = retrieve_limit
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    # ------------------------------------------------------------------ public API

    def prepare_context(
        self,
        query: str,
        sources: Sequence[ContextSource],
        policy: PolicyArg = None,
        *,
        task_type: str | None = None,
        token_budget: int | None = None,
    ) -> ContextResult:
        """Run the full pipeline synchronously."""
        run = self._begin(query, sources, policy, task_type, token_budget)
        t = time.perf_counter()
        outcomes: list[tuple[ContextSource, Any]] = []
        for src in run.sources:
            try:
                outcomes.append((src, src.retrieve(query, limit=self.retrieve_limit)))
            except Exception as exc:
                outcomes.append((src, exc))
        run.timings["retrieve"] = _ms(t)
        return self._finish(run, outcomes)

    async def aprepare_context(
        self,
        query: str,
        sources: Sequence[ContextSource],
        policy: PolicyArg = None,
        *,
        task_type: str | None = None,
        token_budget: int | None = None,
    ) -> ContextResult:
        """Async variant: sources are queried concurrently via ``aretrieve``."""
        run = self._begin(query, sources, policy, task_type, token_budget)
        t = time.perf_counter()
        results = await asyncio.gather(
            *(s.aretrieve(query, limit=self.retrieve_limit) for s in run.sources),
            return_exceptions=True,
        )
        run.timings["retrieve"] = _ms(t)
        return self._finish(run, list(zip(run.sources, results, strict=True)))

    # ------------------------------------------------------------------ internals

    def _cost(self, item: ContextItem) -> int:
        # Index 99 reserves room for a two-digit position in the "[n]" header.
        return self.tokenizer(render_item(item, 99, self.style))

    def _begin(
        self,
        query: str,
        sources: Sequence[ContextSource],
        policy: PolicyArg,
        task_type: str | None,
        token_budget: int | None,
    ) -> _Run:
        t_total = time.perf_counter()
        names = [s.name for s in sources]
        if len(set(names)) != len(names):
            raise ValueError(f"source names must be unique, got {names}")

        t = time.perf_counter()
        if token_budget is not None and (
            isinstance(token_budget, bool) or not isinstance(token_budget, int) or token_budget <= 0
        ):
            raise ValueError("token_budget must be a positive integer")
        plan = self.planner.plan(query, sources, task_type=task_type, token_budget=token_budget)
        effective = resolve_policy(policy, plan.task_type, self.on_no_policy_match)
        effective_budget = self.token_budget if token_budget is None else token_budget
        caps = [effective_budget]
        if effective.max_context_tokens is not None:
            caps.append(effective.max_context_tokens)
        budget = min(caps)
        plan = plan.model_copy(update={"token_budget": budget})

        decisions: list[Decision] = []
        allowed: list[ContextSource] = []
        for src in sources:
            ok, rule, reason = effective.source_allowed(src.name)
            if ok:
                allowed.append(src)
            else:
                decisions.append(
                    Decision(
                        stage="source", action="skipped", source=src.name, rule=rule, reason=reason
                    )
                )
        order = {n: i for i, n in enumerate(plan.preferred_sources)}
        allowed.sort(key=lambda s: order.get(s.name, len(order)))
        run = _Run(
            query=query,
            plan=plan,
            effective=effective,
            budget=budget,
            sources=allowed,
            decisions=decisions,
            t_total=t_total,
        )
        run.timings["plan"] = _ms(t)
        return run

    def _finish(self, run: _Run, outcomes: list[tuple[ContextSource, Any]]) -> ContextResult:
        warnings: list[str] = list(run.plan.notes)
        decisions = run.decisions
        candidates: list[ContextItem] = []
        source_errors = 0

        def record_source_error(src_name: str, exc: BaseException) -> None:
            nonlocal source_errors
            if self.strict:
                raise SourceError(
                    f"source '{src_name}' failed ({type(exc).__name__}); "
                    "exception details omitted to avoid exposing sensitive data"
                ) from None
            source_errors += 1
            decisions.append(
                Decision(
                    stage="source",
                    action="error",
                    source=src_name,
                    reason=(
                        f"source failed ({type(exc).__name__}); "
                        "exception details omitted to avoid exposing sensitive data"
                    ),
                )
            )

        for src, outcome in outcomes:
            if isinstance(outcome, BaseException):
                if isinstance(outcome, (asyncio.CancelledError, KeyboardInterrupt, SystemExit)):
                    raise outcome
                record_source_error(src.name, outcome)
                continue
            # Enforce the orchestration-level cap even when a custom source ignores ``limit``.
            # Materialize only the permitted number of candidates so a misbehaving adapter cannot
            # inflate downstream policy, assembly or optimizer work.
            source_items: list[ContextItem] = []
            try:
                for raw in islice(outcome, self.retrieve_limit):
                    if not isinstance(raw, ContextItem):
                        raise TypeError(
                            f"source returned {type(raw).__name__} instead of ContextItem"
                        )
                    # Policy matches on the registered source name, so a source cannot relabel its
                    # items to dodge source rules.
                    item = (
                        raw
                        if raw.source == src.name
                        else raw.model_copy(update={"source": src.name})
                    )
                    source_items.append(item)
            except Exception as exc:
                record_source_error(src.name, exc)
                continue
            candidates.extend(source_items)

        now = self._clock()
        candidate_tokens = sum(self._cost(i) for i in candidates)

        # --- policy
        t = time.perf_counter()
        permitted: list[ContextItem] = []
        denied = redacted = 0
        for item in candidates:
            try:
                verdict = run.effective.evaluate(item, now)
            except Exception as exc:  # fail closed
                denied += 1
                decisions.append(
                    Decision(
                        stage="policy",
                        action="denied",
                        item_id=item.id,
                        source=item.source,
                        rule="__error__",
                        reason=(
                            "policy evaluation failed, item denied "
                            f"({type(exc).__name__}); exception details omitted"
                        ),
                    )
                )
                continue
            if not verdict.allowed:
                denied += 1
                decisions.append(
                    Decision(
                        stage="policy",
                        action="denied",
                        item_id=item.id,
                        source=item.source,
                        rule=verdict.rule,
                        reason="; ".join(verdict.reasons),
                    )
                )
                continue
            if verdict.redacted:
                redacted += 1
                decisions.append(
                    Decision(
                        stage="policy",
                        action="redacted",
                        item_id=item.id,
                        source=item.source,
                        reason="content matched redact_patterns",
                    )
                )
            permitted.append(verdict.item)
        run.timings["policy"] = _ms(t)

        # --- assembly
        t = time.perf_counter()
        unique, dup_decisions = dedupe(permitted)
        decisions.extend(dup_decisions)
        run.timings["assembly"] = _ms(t)

        # --- optimize
        t = time.perf_counter()
        selected, opt_decisions = self.optimizer.select(
            unique, run.query, run.plan, run.budget, self._cost, now
        )
        decisions.extend(opt_decisions)
        run.timings["optimize"] = _ms(t)

        # --- exact budget check on the rendered text (header width can vary by position)
        def total_cost(items: list[ContextItem]) -> int:
            return sum(
                self.tokenizer(render_item(it, i + 1, self.style)) for i, it in enumerate(items)
            )

        final_tokens = total_cost(selected)
        while selected and final_tokens > run.budget:
            dropped = selected.pop()
            decisions.append(
                Decision(
                    stage="optimizer",
                    action="rejected",
                    item_id=dropped.id,
                    source=dropped.source,
                    reason="trimmed to fit budget after final rendering",
                )
            )
            final_tokens = total_cost(selected)

        # --- defense in depth: nothing denied may be delivered
        for item in selected:
            if not run.effective.evaluate(item, now).allowed:
                raise PolicyViolationError(
                    f"item {item.source}/{item.id} reached the final selection but policy denies it"
                )

        context = render_items(selected, self.style)
        rejected = sum(1 for d in decisions if d.stage == "optimizer" and d.action == "rejected")
        if candidate_tokens:
            reduction = max(0.0, (candidate_tokens - final_tokens) / candidate_tokens * 100)
        else:
            reduction = 0.0
        if not selected:
            warnings.append("no context was selected (nothing retrieved, permitted and relevant)")
        run.timings["total"] = _ms(run.t_total)

        metrics = Metrics(
            token_budget=run.budget,
            candidate_count=len(candidates),
            candidate_tokens=candidate_tokens,
            final_count=len(selected),
            final_tokens=final_tokens,
            token_reduction_pct=round(reduction, 2),
            denied_count=denied,
            redacted_count=redacted,
            duplicate_count=len(dup_decisions),
            rejected_count=rejected,
            source_errors=source_errors,
            latency_ms=run.timings,
        )
        return ContextResult(
            context=context,
            items=selected,
            plan=run.plan,
            policies=run.effective.names,
            decisions=decisions,
            metrics=metrics,
            warnings=warnings,
        )


class _Run:
    """Mutable state for one pipeline invocation."""

    def __init__(
        self,
        *,
        query: str,
        plan: ContextPlan,
        effective: EffectivePolicy,
        budget: int,
        sources: list[ContextSource],
        decisions: list[Decision],
        t_total: float,
    ) -> None:
        self.query = query
        self.plan = plan
        self.effective = effective
        self.budget = budget
        self.sources = sources
        self.decisions = decisions
        self.t_total = t_total
        self.timings: dict[str, float] = {}
