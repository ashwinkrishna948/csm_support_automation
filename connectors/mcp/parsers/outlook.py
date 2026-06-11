from __future__ import annotations

from datetime import datetime
from typing import Any

from connectors.mcp.parsers.base import MessageParser
from domain.models import Signal


class OutlookMessageParser(MessageParser):
    """Parses messages shaped like the Microsoft Graph `messages` resource."""

    def parse(self, raw: dict[str, Any], account_id: str, **context: Any) -> Signal:
        participants = [raw["from"]["emailAddress"]["address"]]
        for recipient in raw.get("toRecipients", []) + raw.get("ccRecipients", []):
            participants.append(recipient["emailAddress"]["address"])

        timestamp = datetime.fromisoformat(raw["receivedDateTime"].replace("Z", "+00:00")).replace(
            tzinfo=None
        )

        return Signal(
            id=raw["id"],
            source="email",
            account_id=account_id,
            timestamp=timestamp,
            participants=participants,
            content=raw["body"]["content"],
            metadata={
                "subject": raw["subject"],
                "thread_id": raw["conversationId"],
                "provider": "outlook",
            },
        )
