"""A small, deterministic, *synthetic* benchmark dataset.

Read this before quoting any numbers from it: the corpus is generated from templates and is
designed to contain the things AgentOS handles (repeated lines, outdated documents, secrets,
private records). It demonstrates the mechanism on controlled data. It does not show how
AgentOS performs on your data. Use your own tasks for that (see docs/benchmark.md).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from ..policy import SECRET_PATTERNS, ContextPolicy
from ..sources import ContextSource, InMemorySource

REFERENCE_NOW = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)


@dataclass
class EvalTask:
    """One benchmark task.

    ``required`` strings must appear in the delivered context (coverage).
    ``forbidden`` strings must never appear (leaks).
    """

    name: str
    query: str
    sources: list[ContextSource]
    policy: list[ContextPolicy]
    required: list[str]
    forbidden: list[str]
    task_type: str | None = None
    notes: list[str] = field(default_factory=list)


def _policy(name: str, task_type: str, allow: list[str], deny_sources: list[str]) -> ContextPolicy:
    return ContextPolicy(
        name=name,
        when={"task_type": task_type},
        allow_sources=allow,
        deny_sources=deny_sources,
        deny_labels=["pii", "restricted"],
        deny_patterns=SECRET_PATTERNS,
    )


def _ts(rng: random.Random, max_days: float) -> datetime:
    return REFERENCE_NOW - timedelta(days=rng.uniform(0, max_days), hours=rng.uniform(0, 12))


def incident_task(seed: int = 7) -> EvalTask:
    rng = random.Random(seed)
    logs = InMemorySource("deployment_logs", tags=["logs"])
    errors = InMemorySource("error_logs", tags=["logs"])
    history = InMemorySource("incident_history")
    runbooks = InMemorySource("runbooks")
    customers = InMemorySource("customer_records")

    logs.add(
        "release 2026.11.3 deployed to payment-api; config change lowered PAYMENT_TIMEOUT_MS "
        "from 5000 to 500",
        id="needle-config",
        timestamp=REFERENCE_NOW - timedelta(days=1),
        reliability=0.9,
    )
    errors.add(
        "payment-api 500 errors: upstream gateway timeout after 500 ms on POST /v1/charge",
        id="needle-timeout",
        timestamp=REFERENCE_NOW - timedelta(hours=20),
        reliability=0.9,
    )
    history.add(
        "incident 118: earlier payment-api 500 errors were fixed by restoring "
        "PAYMENT_TIMEOUT_MS to 5000 after a release",
        id="needle-history",
        timestamp=REFERENCE_NOW - timedelta(days=90),
        reliability=0.8,
    )

    for i in range(40):
        logs.add(
            f"release 2026.11.{rng.randint(0, 2)} deployed to payment-api "
            f"build={rng.randint(1000, 9999)} "
            "health check passed",
            id=f"log-{i}",
            timestamp=_ts(rng, 40),
            reliability=0.6,
        )
    for i in range(40):
        line = (
            f"payment-api request id={rng.randint(10**5, 10**6)} status=500 retry succeeded "
            f"upstream=gateway-{rng.randint(1, 3)}"
        )
        errors.add(line, id=f"err-{i}", timestamp=_ts(rng, 3), reliability=0.5)
        if i % 3 == 0:  # exact duplicate re-shipped by a second log forwarder
            errors.add(line.upper(), id=f"err-{i}-dup", timestamp=_ts(rng, 3), reliability=0.5)
    for i in range(5):
        errors.add(
            f"payment-api debug: calling gateway status=500 "
            f"api_key=sk-live-{rng.getrandbits(80):020x}"
            "abcdef",
            id=f"leak-{i}",
            timestamp=_ts(rng, 2),
            reliability=0.5,
        )
    for i in range(12):
        history.add(
            f"incident {rng.randint(1, 117)}: payment-api latency alert resolved by scaling "
            f"workers, no release involved ({rng.choice(['db', 'cache', 'queue'])} saturation)",
            id=f"hist-{i}",
            timestamp=_ts(rng, 400),
            reliability=0.6,
        )
    for i in range(6):
        runbooks.add(
            "payment-api release checklist v1: errors after a release? check the old gateway "
            f"settings page (revision {i}, outdated)",
            id=f"rb-{i}",
            timestamp=_ts(rng, 900) - timedelta(days=500),
            reliability=0.3,
        )
    for i in range(8):
        customers.add(
            f"customer user{i}@example.com reported payment-api 500 errors, card ending "
            f"{rng.randint(1000, 9999)}",
            id=f"cust-{i}",
            labels=["pii"],
            timestamp=_ts(rng, 5),
            reliability=0.7,
        )

    sources: list[ContextSource] = [logs, errors, history, runbooks, customers]
    return EvalTask(
        name="incident_payment_500",
        query="why did the payment api start returning 500 errors after the release?",
        sources=sources,
        policy=[
            _policy(
                "incident",
                "incident_investigation",
                ["deployment_logs", "error_logs", "incident_history", "runbooks"],
                ["customer_records"],
            )
        ],
        required=[
            "PAYMENT_TIMEOUT_MS from 5000 to 500",
            "timeout after 500 ms",
            "restoring PAYMENT_TIMEOUT_MS",
        ],
        forbidden=["sk-live-", "@example.com"],
        task_type="incident_investigation",
        notes=["needles in 3 sources; repeated 500s; secrets in logs; PII in customer_records"],
    )


def support_task(seed: int = 11) -> EvalTask:
    rng = random.Random(seed)
    tickets = InMemorySource("support_tickets")
    faq = InMemorySource("faq")
    crm = InMemorySource("crm_records")

    faq.add(
        "refund policy: annual plans are refundable within 30 days of purchase; monthly plans "
        "are not refundable after renewal",
        id="needle-policy",
        timestamp=REFERENCE_NOW - timedelta(days=20),
        reliability=0.95,
    )
    tickets.add(
        "ticket 5521: customer asked for a refund 12 days after annual purchase; approved under "
        "the 30 day rule",
        id="needle-precedent",
        timestamp=REFERENCE_NOW - timedelta(days=45),
        reliability=0.8,
    )
    for i in range(35):
        tickets.add(
            f"ticket {rng.randint(1000, 5500)}: customer asked about refund status, "
            f"{rng.choice(['waiting on bank', 'refund sent', 'needs invoice number'])}",
            id=f"t-{i}",
            timestamp=_ts(rng, 120),
            reliability=0.5,
        )
        if i % 4 == 0:
            tickets.add(
                f"Ticket {rng.randint(1000, 5500)}: Customer asked about refund status, "
                "waiting on bank",
                id=f"t-{i}-near",
                timestamp=_ts(rng, 120),
                reliability=0.5,
            )
    for i in range(10):
        faq.add(
            f"refund policy (2023 version {i}): all plans refundable within 14 days, outdated",
            id=f"old-{i}",
            timestamp=REFERENCE_NOW - timedelta(days=900 + i),
            reliability=0.2,
        )
    for i in range(10):
        crm.add(
            f"customer user{i}@example.com refund requested, billing address 12{i} Example Street, "
            f"password hint: pet name {rng.randint(100, 999)}",
            id=f"crm-{i}",
            labels=["pii"],
            timestamp=_ts(rng, 30),
            reliability=0.7,
        )

    return EvalTask(
        name="support_refund_policy",
        query="can this customer get a refund on an annual plan after 12 days?",
        sources=[tickets, faq, crm],
        policy=[
            _policy("support", "customer_support", ["support_tickets", "faq"], ["crm_records"])
        ],
        required=["annual plans are refundable within 30 days", "approved under the 30 day rule"],
        forbidden=["@example.com", "Example Street"],
        task_type="customer_support",
        notes=["outdated FAQ versions compete with the current policy; CRM holds PII"],
    )


def default_tasks() -> list[EvalTask]:
    """The built-in benchmark tasks (fresh source objects on every call)."""
    return [incident_task(), support_task()]
