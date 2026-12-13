"""Turn selected items into the text block handed to the model."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Literal

from .models import ContextItem

Style = Literal["tagged", "plain"]


def render_item(item: ContextItem, index: int, style: Style = "tagged") -> str:
    """Render one item. ``tagged`` keeps source and time so the model can cite and weigh it."""
    if style == "plain":
        return item.content
    when = f" time={item.timestamp.date().isoformat()}" if item.timestamp else ""
    return f"[{index}] source={item.source}{when}\n{item.content}"


def render_items(items: Sequence[ContextItem], style: Style = "tagged") -> str:
    """Render items separated by blank lines."""
    return "\n\n".join(render_item(it, i + 1, style) for i, it in enumerate(items))


def render_untrusted_context(context: str) -> str:
    """Serialize retrieved context as JSON data for safer prompt-boundary handling.

    JSON encoding preserves the context as a data value rather than interpolating it as
    free-form prompt structure. This is a mitigation only: models can still be influenced by
    malicious instructions inside retrieved content.
    """
    return json.dumps({"retrieved_context": context}, ensure_ascii=False)
