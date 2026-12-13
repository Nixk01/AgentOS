"""Context sources: the adapter interface plus two ready-made implementations.

Bring your own retrieval: wrap any existing retriever (vector DB, SQL, API) with
:class:`CallableSource`, or subclass :class:`ContextSource`.
"""

from __future__ import annotations

import asyncio
import math
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime
from itertools import islice
from typing import Any

from .models import ContextItem
from .tokens import words


class ContextSource(ABC):
    """Interface every source implements.

    ``name`` is what policies match against (``allow_sources`` / ``deny_sources``).
    ``tags`` are free-form hints the planner can use to prefer a source for a task.
    """

    def __init__(self, name: str, tags: Iterable[str] = ()) -> None:
        if not name or not name.strip():
            raise ValueError("a context source needs a non-empty name")
        self.name = name
        self.tags = frozenset(tags)

    @abstractmethod
    def retrieve(self, query: str, *, limit: int = 20) -> list[ContextItem]:
        """Return up to ``limit`` candidate items for ``query``."""

    async def aretrieve(self, query: str, *, limit: int = 20) -> list[ContextItem]:
        """Async variant. The default runs :meth:`retrieve` in a worker thread."""
        return await asyncio.to_thread(self.retrieve, query, limit=limit)


def _coerce(raw: ContextItem | dict[str, Any], source_name: str, index: int) -> ContextItem:
    if isinstance(raw, ContextItem):
        return raw if raw.source else raw.model_copy(update={"source": source_name})
    data = dict(raw)
    data.setdefault("source", source_name)
    data.setdefault("id", f"{source_name}-{index}")
    return ContextItem.model_validate(data)


class CallableSource(ContextSource):
    """Wrap an existing retriever function.

    ``fn(query, limit)`` may return :class:`ContextItem` objects or plain dicts with at least a
    ``content`` key. Missing ``source`` and ``id`` fields are filled in.
    """

    def __init__(
        self,
        name: str,
        fn: Callable[[str, int], Sequence[ContextItem | dict[str, Any]]],
        tags: Iterable[str] = (),
    ) -> None:
        super().__init__(name, tags)
        self._fn = fn

    def retrieve(self, query: str, *, limit: int = 20) -> list[ContextItem]:
        return [
            _coerce(r, self.name, i)
            for i, r in enumerate(islice(self._fn(query, limit), max(0, limit)))
        ]


class InMemorySource(ContextSource):
    """A small BM25-ranked in-memory store. Good for tests, demos and small corpora.

    Scores are normalized per query so the best hit is 1.0. That makes them comparable within
    one source but not across sources.
    """

    def __init__(self, name: str, tags: Iterable[str] = (), *, k1: float = 1.5, b: float = 0.75):
        super().__init__(name, tags)
        self._k1 = k1
        self._b = b
        self._items: list[ContextItem] = []
        self._tf: list[Counter[str]] = []
        self._df: Counter[str] = Counter()
        self._total_len = 0

    def __len__(self) -> int:
        return len(self._items)

    def add(
        self,
        content: str,
        *,
        id: str | None = None,
        labels: Iterable[str] = (),
        timestamp: datetime | None = None,
        reliability: float = 0.5,
        pinned: bool = False,
        metadata: dict[str, Any] | None = None,
    ) -> ContextItem:
        """Add one document and return the stored item."""
        item = ContextItem(
            id=id or f"{self.name}-{len(self._items)}",
            content=content,
            source=self.name,
            labels=set(labels),
            timestamp=timestamp,
            reliability=reliability,
            pinned=pinned,
            metadata=metadata or {},
        )
        self.add_item(item)
        return item

    def add_item(self, item: ContextItem) -> None:
        """Add an existing item (its ``source`` is forced to this source's name)."""
        if item.source != self.name:
            item = item.model_copy(update={"source": self.name})
        tf = Counter(words(item.content))
        self._items.append(item)
        self._tf.append(tf)
        self._df.update(tf.keys())
        self._total_len += sum(tf.values())

    def extend(self, items: Iterable[ContextItem]) -> None:
        for item in items:
            self.add_item(item)

    def retrieve(self, query: str, *, limit: int = 20) -> list[ContextItem]:
        q_terms = set(words(query))
        n = len(self._items)
        if n == 0 or not q_terms:
            return []
        avg_len = (self._total_len / n) or 1.0
        scored: list[tuple[float, int]] = []
        for idx, tf in enumerate(self._tf):
            doc_len = sum(tf.values()) or 1
            s = 0.0
            for term in q_terms:
                f = tf.get(term, 0)
                if not f:
                    continue
                df = self._df[term]
                idf = math.log(1.0 + (n - df + 0.5) / (df + 0.5))
                denom = f + self._k1 * (1 - self._b + self._b * doc_len / avg_len)
                s += idf * f * (self._k1 + 1) / denom
            if s > 0:
                scored.append((s, idx))
        if not scored:
            return []
        scored.sort(key=lambda t: (-t[0], t[1]))
        top = scored[: max(0, limit)]
        if not top:
            return []
        best = top[0][0]
        return [self._items[i].model_copy(update={"score": round(s / best, 6)}) for s, i in top]
