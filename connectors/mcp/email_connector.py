from __future__ import annotations

from datetime import datetime

from connectors.base import SourceConnector
from connectors.mcp.client import MCPClient
from connectors.mcp.parsers.base import MessageParser
from connectors.mcp.parsers.gmail import GmailMessageParser
from connectors.mcp.parsers.outlook import OutlookMessageParser
from domain.models import Signal

_PARSERS: dict[str, MessageParser] = {
    "gmail": GmailMessageParser(),
    "outlook": OutlookMessageParser(),
}

_LIST_TOOL = {
    "gmail": "gmail.list_messages",
    "outlook": "outlook.list_messages",
}


class EmailMCPConnector(SourceConnector):
    """Email connector backed by an MCP client.

    Same `SourceConnector` interface regardless of mailbox provider — the
    provider only determines which MCP tool is called and which parser
    normalizes the result into `Signal`.
    """

    source_name = "email"

    def __init__(self, mcp_client: MCPClient, provider: str):
        if provider not in _PARSERS:
            raise ValueError(f"Unsupported email provider: {provider!r}")
        self.mcp_client = mcp_client
        self.provider = provider
        self.parser = _PARSERS[provider]

    def fetch_signals(
        self, account_id: str, since: datetime, until: datetime | None = None
    ) -> list[Signal]:
        raw_messages = self.mcp_client.call_tool(
            _LIST_TOOL[self.provider], {"account_id": account_id, "since": since.isoformat()}
        )
        signals = (self.parser.parse(raw, account_id) for raw in raw_messages)
        return [s for s in signals if since <= s.timestamp and (until is None or s.timestamp < until)]
