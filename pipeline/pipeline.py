"""Pipeline orchestrator — runs stages in sequence over raw Signals.

Default stage order: normalize -> deduplicate -> filter relevance ->
link entities. Each stage's full output (including filtered-out and
duplicate items, with their flags set) is preserved for transparency/audit;
`relevant_signals()` narrows that down to what the Insight Agent should
actually see.
"""

from __future__ import annotations

from domain.models import AccountContext, ProcessedSignal, Signal
from pipeline.base import PipelineStage
from pipeline.deduplicator import DeduplicationStage
from pipeline.entity_linker import EntityLinkingStage
from pipeline.normalizer import NormalizationStage
from pipeline.relevance import RelevanceFilterStage

DEFAULT_STAGES: list[PipelineStage] = [
    NormalizationStage(),
    DeduplicationStage(),
    RelevanceFilterStage(),
    EntityLinkingStage(),
]


class Pipeline:
    def __init__(self, stages: list[PipelineStage] | None = None):
        self.stages = stages if stages is not None else DEFAULT_STAGES

    def run(self, signals: list[Signal], context: AccountContext) -> list[ProcessedSignal]:
        items = [
            ProcessedSignal(signal=signal, cleaned_content=signal.content) for signal in signals
        ]
        for stage in self.stages:
            items = stage.process(items, context)
        return items

    @staticmethod
    def relevant_signals(items: list[ProcessedSignal]) -> list[ProcessedSignal]:
        """The subset of processed items the Insight Agent should consume:
        relevant, and not a duplicate of another signal."""
        return [item for item in items if item.is_relevant and item.duplicate_of is None]
