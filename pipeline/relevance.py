"""Relevance filter — drops signals that don't relate to anything in the
account's tracked context.

A signal is relevant if its cleaned content has meaningful token overlap
with the account's "topic vocabulary": licensed modules, open items,
success criteria, and known risks. Platform telemetry is always relevant —
it's structured usage data, not free-text noise.

`MIN_OVERLAP` of 2 (rather than 1) avoids single-generic-word false
positives — e.g. a newsletter forward that happens to say "workforce"
shouldn't be flagged just because "mobile_workforce" is a licensed module.
"""

from __future__ import annotations

from domain.models import AccountContext, ProcessedSignal
from pipeline.base import PipelineStage
from pipeline.text_utils import tokenize


class RelevanceFilterStage(PipelineStage):
    MIN_OVERLAP = 2

    def process(
        self, items: list[ProcessedSignal], context: AccountContext
    ) -> list[ProcessedSignal]:
        topic_vocabulary = self._build_topic_vocabulary(context)

        for item in items:
            if item.signal.source == "platform":
                item.is_relevant = True
                item.relevance_reason = "platform telemetry is always evaluated"
                continue

            overlap = tokenize(item.cleaned_content) & topic_vocabulary
            if len(overlap) >= self.MIN_OVERLAP:
                item.is_relevant = True
                item.relevance_reason = f"mentions tracked topics: {', '.join(sorted(overlap))}"
            else:
                item.is_relevant = False
                item.relevance_reason = "no meaningful overlap with tracked account context"

        return items

    @staticmethod
    def _build_topic_vocabulary(context: AccountContext) -> set[str]:
        text_parts: list[str] = []
        text_parts.extend(module.replace("_", " ") for module in context.modules_licensed)
        text_parts.extend(item.description for item in context.open_items)
        text_parts.extend(context.success_criteria)
        text_parts.extend(context.known_risks)
        return tokenize(" ".join(text_parts))
