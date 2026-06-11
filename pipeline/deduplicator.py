"""Deduplication stage — collapses cross-source duplicates.

The same update often shows up twice (e.g. a CSM posts an internal Slack
summary of a customer email). We mark the lower-priority copy as a
duplicate of the canonical one rather than dropping it outright, so the
Thread can still show both if needed — but it won't be double-counted in
the digest.

Two signals are considered duplicates if they fall within `TIME_WINDOW` of
each other and their cleaned content has token-overlap (Jaccard) at or
above `SIMILARITY_THRESHOLD`. Platform telemetry is excluded — its
boilerplate phrasing ("module_usage_report: X had Y active users...") makes
distinct records look textually similar, but each is a distinct structured
data point, not a retelling of the same event.
"""

from __future__ import annotations

from datetime import timedelta

from domain.models import AccountContext, ProcessedSignal
from pipeline.base import PipelineStage
from pipeline.text_utils import jaccard_similarity, tokenize

# email > slack > platform: prefer the more "official" record as canonical
_SOURCE_PRIORITY = {"email": 0, "slack": 1, "platform": 2}


class DeduplicationStage(PipelineStage):
    SIMILARITY_THRESHOLD = 0.2
    TIME_WINDOW = timedelta(hours=6)

    def process(
        self, items: list[ProcessedSignal], context: AccountContext
    ) -> list[ProcessedSignal]:
        token_cache = {id(item): tokenize(item.cleaned_content) for item in items}

        for i, item_a in enumerate(items):
            if item_a.duplicate_of:
                continue
            if item_a.signal.source == "platform":
                continue

            for item_b in items[i + 1 :]:
                if item_b.duplicate_of or item_b.signal.source == "platform":
                    continue
                if abs(item_a.signal.timestamp - item_b.signal.timestamp) > self.TIME_WINDOW:
                    continue

                similarity = jaccard_similarity(token_cache[id(item_a)], token_cache[id(item_b)])
                if similarity >= self.SIMILARITY_THRESHOLD:
                    canonical, duplicate = self._pick_canonical(item_a, item_b)
                    duplicate.duplicate_of = canonical.signal.id

        return items

    @staticmethod
    def _pick_canonical(
        item_a: ProcessedSignal, item_b: ProcessedSignal
    ) -> tuple[ProcessedSignal, ProcessedSignal]:
        priority_a = _SOURCE_PRIORITY.get(item_a.signal.source, 99)
        priority_b = _SOURCE_PRIORITY.get(item_b.signal.source, 99)
        if priority_a <= priority_b:
            return item_a, item_b
        return item_b, item_a
