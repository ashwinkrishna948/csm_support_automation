from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from connectors.mcp.parsers.base import MessageParser
from domain.models import Signal


class SlackMessageParser(MessageParser):
    """Parses messages shaped like the Slack `conversations.history` response.

    Slack messages reference users and channels by opaque ID. The connector
    fetches `users` and `channels` lookup maps separately (as a real MCP
    Slack server would require) and passes them in as context so the parser
    can resolve human-readable identities.
    """

    def parse(self, raw: dict[str, Any], account_id: str, **context: Any) -> Signal:
        users: dict[str, dict] = context.get("users", {})
        channels: dict[str, dict] = context.get("channels", {})

        user_info = users.get(raw["user"], {})
        channel_info = channels.get(raw["channel"], {})

        timestamp = datetime.fromtimestamp(float(raw["ts"]), tz=timezone.utc).replace(tzinfo=None)
        participant = user_info.get("email", raw["user"])

        return Signal(
            id=f"{raw['channel']}-{raw['ts']}",
            source="slack",
            account_id=account_id,
            timestamp=timestamp,
            participants=[participant],
            content=raw["text"],
            metadata={
                "channel": channel_info.get("name", raw["channel"]),
                "provider": "slack",
            },
        )
