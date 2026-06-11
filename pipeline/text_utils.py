"""Shared lightweight text utilities for the preprocessing stages.

Deliberately heuristic (token-set overlap, no ML) so the pipeline is fast,
deterministic, and testable without an LLM. A future stage can swap these
for embedding-based similarity / classifiers behind the same
`PipelineStage` interface without changing callers.
"""

from __future__ import annotations

import re

STOPWORDS = {
    "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "is", "it",
    "this", "that", "with", "at", "be", "we", "our", "i", "you", "your",
    "are", "was", "were", "has", "have", "had", "not", "but", "as", "by",
    "from", "will", "would", "can", "could", "up", "out", "again", "still",
    "been", "just", "also", "got", "get", "now", "then", "so", "if", "do",
    "did", "does", "about",
}

_WORD_RE = re.compile(r"[a-z']+")


def tokenize(text: str) -> set[str]:
    """Lowercase, extract word tokens, drop stopwords and very short words."""
    words = _WORD_RE.findall(text.lower())
    return {w for w in words if w not in STOPWORDS and len(w) > 2}


def jaccard_similarity(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)
