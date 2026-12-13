"""Token counting and small text utilities.

The default tokenizer is a heuristic (about 4 characters per token). It is fast and
dependency-free, but it is only an estimate and can be off by 25% or more depending on the
model and the text. For hard limits, pass your provider's real tokenizer::

    import tiktoken
    enc = tiktoken.get_encoding("cl100k_base")
    agentos = AgentOS(tokenizer=lambda text: len(enc.encode(text)))
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable

Tokenizer = Callable[[str], int]

_WORD_RE = re.compile(r"[a-z0-9]+")

_STOPWORD_TEXT = (
    "a an and are as at be but by for from had has have how i if in into is it its of on or "
    "our so than that the their then there these they this to was we were what when where "
    "which who why will with you your did do does after before"
)
_STOPWORDS = frozenset(_STOPWORD_TEXT.split())


def approx_tokens(text: str) -> int:
    """Estimate token count as ceil(chars / 4). Empty text costs 0 tokens."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def words(text: str) -> list[str]:
    """Lowercase alphanumeric words with stopwords removed."""
    return [w for w in _WORD_RE.findall(text.lower()) if w not in _STOPWORDS]


def jaccard(a: set[str], b: set[str]) -> float:
    """Jaccard similarity of two sets (0.0 when either is empty)."""
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)
