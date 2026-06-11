"""Abstract source connector — Strategy/Adapter pattern.

Every data source (email, Slack, platform telemetry, future sources like
Zendesk or Jira) implements this same interface. The pipeline only ever
talks to `SourceConnector`, never to a concrete source — so swapping a mock
JSON-backed connector for a real MCP-backed one requires no changes
downstream.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from domain.models import Signal


class SourceConnector(ABC):
    """Fetches Signals for a given account since a given timestamp."""

    source_name: str

    @abstractmethod
    def fetch_signals(
        self, account_id: str, since: datetime, until: datetime | None = None
    ) -> list[Signal]:
        """Return signals for `account_id` with `since <= timestamp < until`.

        `until=None` means no upper bound (everything available since
        `since`). A weekly run passes both bounds to scope the fetch to its
        review window.
        """
        raise NotImplementedError
