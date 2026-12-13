# Sources & Retrieval

Every retriever in AgentOS implements [`ContextSource`](api-reference.md#contextsource).

## `InMemorySource`

A dependency-free BM25-ranked store for tests, demos, and small corpora.

```python
from agentos import InMemorySource

kb = InMemorySource("docs", tags=["docs"])
kb.add("Retries use exponential backoff.", id="r1", labels=["eng"], reliability=0.9)
hits = kb.retrieve("exponential backoff", limit=5)
```

Scores are normalized per query (`best_hit = 1.0`).

## `CallableSource`

Wrap any existing retriever function `fn(query: str, limit: int)` returning `ContextItem` objects or `dict`s (at minimum `{"content": "..."}`):

```python
from agentos import CallableSource


def search(query: str, limit: int):
    return [{"id": "1", "content": "Timeout is 500ms.", "score": 0.92, "labels": ["ops"]}]


src = CallableSource("vector_db", search, tags=["docs"])
```

- Missing `source` and `id` fields are filled automatically.
- `CallableSource.retrieve` bounds iteration with `islice(..., max(0, limit))`, and `AgentOS` enforces `retrieve_limit` at the orchestration boundary.

## Custom `ContextSource` Subclass

```python
from agentos import ContextItem, ContextSource


class MySQLSource(ContextSource):
    def retrieve(self, query: str, *, limit: int = 20) -> list[ContextItem]:
        # Query your DB and return ContextItem objects
        return [ContextItem(id="row-1", content="...", source=self.name, score=0.8)]
```

- By default, `aretrieve` runs `retrieve` in a worker thread via `asyncio.to_thread`. Override `async def aretrieve(...)` for native async I/O.
- `AgentOS` always stamps returned items with the registered `src.name` so a source cannot spoof another source's identity.
- If a source raises or returns malformed output, `AgentOS(strict=False)` records a sanitized `source_errors` trace without leaking exception details; `AgentOS(strict=True)` raises `SourceError`.
