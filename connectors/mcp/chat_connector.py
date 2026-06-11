from __future__ import annotations

from datetime import datetime

from connectors.base import SourceConnector
from connectors.mcp.client import MCPClient
from connectors.mcp.parsers.slack import SlackMessageParser
from domain.models import Signal


class SlackMCPConnector(SourceConnector):
    """Slack connector backed by an MCP client.

    Slack messages reference users/channels by ID, so fetching signals
    requires resolving those lookups in addition to the message history —
    this mirrors what a real MCP Slack server interaction looks like.
    """

    source_name = "slack"

    def __init__(self, mcp_client: MCPClient):
        self.mcp_client = mcp_client
        self.parser = SlackMessageParser()

    def fetch_signals(
        self, account_id: str, since: datetime, until: datetime | None = None
    ) -> list[Signal]:
        raw_messages = self.mcp_client.call_tool(
            "slack.conversations_history", {"account_id": account_id, "since": since.isoformat()}
        )
        users = self.mcp_client.call_tool("slack.users_info", {})
        channels = self.mcp_client.call_tool("slack.conversations_info", {})

        signals = (
            self.parser.parse(raw, account_id, users=users, channels=channels)
            for raw in raw_messages
        )
        return [s for s in signals if since <= s.timestamp and (until is None or s.timestamp < until)]
