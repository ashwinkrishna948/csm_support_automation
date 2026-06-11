"""Abstract pipeline stage — Chain of Responsibility / Pipeline pattern.

Each stage takes the full list of `ProcessedSignal`s plus the account's
`AccountContext` (needed for relevance/entity-linking decisions) and returns
a (possibly mutated) list. Stages run in sequence; adding a new stage means
adding a new `PipelineStage` subclass and registering it in `Pipeline`.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from domain.models import AccountContext, ProcessedSignal


class PipelineStage(ABC):
    @abstractmethod
    def process(
        self, items: list[ProcessedSignal], context: AccountContext
    ) -> list[ProcessedSignal]:
        raise NotImplementedError
