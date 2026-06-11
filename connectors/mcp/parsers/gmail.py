from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from connectors.mcp.parsers.base import MessageParser
from domain.models import Signal

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def _extract_emails(*header_values: str) -> list[str]:
    addresses: list[str] = []
    for value in header_values:
        if not value:
            continue
        addresses.extend(_EMAIL_RE.findall(value))
    return addresses


class GmailMessageParser(MessageParser):
    """Parses messages shaped like the Gmail API `messages.get` response."""

    def parse(self, raw: dict[str, Any], account_id: str, **context: Any) -> Signal:
        headers = {h["name"]: h["value"] for h in raw["payload"]["headers"]}
        participants = _extract_emails(
            headers.get("From", ""), headers.get("To", ""), headers.get("Cc", "")
        )
        timestamp = datetime.fromtimestamp(int(raw["internalDate"]) / 1000, tz=timezone.utc).replace(
            tzinfo=None
        )

        return Signal(
            id=raw["id"],
            source="email",
            account_id=account_id,
            timestamp=timestamp,
            participants=participants,
            content=raw["payload"]["body"]["data"],
            metadata={
                "subject": headers.get("Subject", ""),
                "thread_id": raw["threadId"],
                "provider": "gmail",
            },
        )
