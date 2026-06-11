"""Repository abstractions — Repository pattern.

These are the persistence boundary for the system's first-class state:
AccountContext (baseline), ProcessedSignals (cold-storage archive of what
each weekly run looked at), WeeklySnapshot (the compact carried-forward
memory), and InsightRunRecord (the index that makes a run reproducible).

JSON file-backed implementations live in `json_store.py`. Swapping to a
real database later means new implementations of these same interfaces —
nothing above the storage layer changes.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from domain.models import AccountContext, InsightRunRecord, ProcessedSignal, WeeklySnapshot


class ContextRepository(ABC):
    @abstractmethod
    def get(self, account_id: str) -> AccountContext:
        raise NotImplementedError

    @abstractmethod
    def save(self, context: AccountContext) -> None:
        raise NotImplementedError

    @abstractmethod
    def list_account_ids(self) -> list[str]:
        """All account ids with a known context (managed or seed)."""
        raise NotImplementedError


class SignalArchiveRepository(ABC):
    """Cold storage for processed signals — persisted for audit and
    reproducibility, not loaded into the agent's prompt by default."""

    @abstractmethod
    def save(self, account_id: str, week_of: str, items: list[ProcessedSignal]) -> None:
        raise NotImplementedError

    @abstractmethod
    def get(self, account_id: str, week_of: str) -> list[ProcessedSignal]:
        raise NotImplementedError


class SnapshotRepository(ABC):
    @abstractmethod
    def save(self, snapshot: WeeklySnapshot) -> None:
        raise NotImplementedError

    @abstractmethod
    def get(self, account_id: str, week_of: str) -> WeeklySnapshot | None:
        raise NotImplementedError

    @abstractmethod
    def get_latest(self, account_id: str) -> WeeklySnapshot | None:
        raise NotImplementedError

    @abstractmethod
    def get_all(self, account_id: str) -> list[WeeklySnapshot]:
        raise NotImplementedError


class RunRecordRepository(ABC):
    @abstractmethod
    def save(self, record: InsightRunRecord) -> None:
        raise NotImplementedError

    @abstractmethod
    def get(self, run_id: str) -> InsightRunRecord | None:
        raise NotImplementedError
