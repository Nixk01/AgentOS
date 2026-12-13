"""Assembly: normalization and exact-duplicate removal."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone

from .models import ContextItem, Decision

_EPOCH = datetime.fromtimestamp(0, tz=timezone.utc)


def content_key(text: str) -> str:
    """Case- and whitespace-insensitive key used to detect exact duplicates."""
    return " ".join(text.lower().split())


def _rank(item: ContextItem) -> tuple[float, datetime]:
    return (item.score or 0.0, item.timestamp or _EPOCH)


def dedupe(items: Sequence[ContextItem]) -> tuple[list[ContextItem], list[Decision]]:
    """Drop items whose normalized content is identical to another item's.

    The survivor is the one with the highest source score, then the newest timestamp, then the
    earliest position. Survivors keep their original relative order. Near-duplicates are handled
    later by the optimizer's redundancy penalty.
    """
    winners: dict[str, int] = {}
    for idx, item in enumerate(items):
        key = content_key(item.content)
        cur = winners.get(key)
        if cur is None or _rank(item) > _rank(items[cur]):
            winners[key] = idx

    kept: list[ContextItem] = []
    decisions: list[Decision] = []
    for idx, item in enumerate(items):
        winner = items[winners[content_key(item.content)]]
        if winners[content_key(item.content)] == idx:
            kept.append(item)
        else:
            decisions.append(
                Decision(
                    stage="assembly",
                    action="deduplicated",
                    item_id=item.id,
                    source=item.source,
                    reason=f"identical content to {winner.source}/{winner.id}",
                )
            )
    return kept, decisions
