"""MCP client abstraction.

`MCPClient` represents "a connection to an MCP server that exposes tools"
(e.g. a Gmail MCP server, a Slack MCP server). Connectors call `call_tool`
and get back raw, provider-shaped data — exactly what a real MCP server
would return for that tool.

`FakeMCPClient` returns canned fixtures shaped like real provider API
responses (Gmail API, Microsoft Graph, Slack Web API), so the connector and
parser logic can be fully exercised without a live MCP server or
credentials. Swapping in a real MCP-backed client later requires no changes
to the connectors or parsers — only to which `MCPClient` is constructed.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

DEFAULT_FIXTURES_DIR = Path(__file__).resolve().parent.parent.parent / "mock_data" / "mcp_responses"


class MCPClient(ABC):
    """A connection to an MCP server exposing a set of callable tools."""

    @abstractmethod
    def call_tool(self, tool_name: str, params: dict[str, Any]) -> Any:
        """Invoke `tool_name` with `params` and return the raw result."""
        raise NotImplementedError


class FakeMCPClient(MCPClient):
    """Returns fixture data shaped like real MCP tool responses.

    Each tool name maps to a fixture file. List-returning tools (e.g.
    `gmail.list_messages`) are scoped to a single `account_id` so that
    requests for accounts we have no fixture data for return an empty list,
    mirroring how a real server would behave for an account it has no
    access to.
    """

    _TOOL_FIXTURES = {
        "gmail.list_messages": "gmail_messages.json",
        "outlook.list_messages": "outlook_messages.json",
        "slack.conversations_history": "slack_messages.json",
        "slack.users_info": "slack_users.json",
        "slack.conversations_info": "slack_channels.json",
    }

    # Account scoping for list-style tools — a real MCP server would only
    # return data for accounts/mailboxes it's connected to.
    _SCOPED_TOOLS = {
        "gmail.list_messages": "helios_grid",
        "outlook.list_messages": "helios_grid",
        "slack.conversations_history": "helios_grid",
    }

    def __init__(self, fixtures_dir: Path | str = DEFAULT_FIXTURES_DIR):
        self.fixtures_dir = Path(fixtures_dir)

    def call_tool(self, tool_name: str, params: dict[str, Any]) -> Any:
        if tool_name not in self._TOOL_FIXTURES:
            raise ValueError(f"Unknown MCP tool: {tool_name}")

        scoped_account = self._SCOPED_TOOLS.get(tool_name)
        if scoped_account is not None and params.get("account_id") != scoped_account:
            return []

        path = self.fixtures_dir / self._TOOL_FIXTURES[tool_name]
        with open(path) as f:
            return json.load(f)
