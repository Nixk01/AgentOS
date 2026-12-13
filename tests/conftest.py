from __future__ import annotations

from datetime import datetime, timezone

import pytest

from agentos import InMemorySource

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)


@pytest.fixture
def now() -> datetime:
    return NOW


@pytest.fixture
def logs() -> InMemorySource:
    s = InMemorySource("logs")
    s.add("payment api returned 500 after release 42", id="a", labels=["eng"])
    s.add("payment api latency normal on tuesday", id="b", labels=["eng"])
    s.add("cafeteria serves soup", id="c", labels=["misc"])
    return s
