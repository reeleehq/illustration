"""Small text helpers shared by the video-retrieval modules (words of a text, overlap with a query)."""

from __future__ import annotations

import re

__all__ = ["word_overlap"]

_WORD = re.compile(r"\w+", re.UNICODE)


def _words(text: str) -> set[str]:
    return {w.lower() for w in _WORD.findall(text or "")}


def word_overlap(query: str, text: str) -> float:
    """The share of the query's words that ``text`` has, 0 to 1.

    >>> word_overlap("red kite flying", "A red kite over the hill"), word_overlap("", "x")
    (0.6666666666666666, 0.0)
    """
    wanted = _words(query)
    return len(wanted & _words(text)) / len(wanted) if wanted else 0.0
