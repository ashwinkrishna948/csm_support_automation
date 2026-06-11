"""Abstract message parser — Strategy pattern.

Each provider returns messages in its own shape (Gmail API, Microsoft
Graph, Slack Web API). A `MessageParser` knows how to turn one raw
provider-shaped message into our internal `Signal`. Connectors are
parameterized by parser, so adding a new provider means adding a new parser
— the connector and pipeline are unchanged.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from domain.models import Signal


class MessageParser(ABC):
    @abstractmethod
    def parse(self, raw: dict[str, Any], account_id: str, **context: Any) -> Signal:
        """Convert one raw provider message into a Signal."""
        raise NotImplementedError
