"""Platform telemetry connector.

Unlike email/Slack, platform usage data is first-party — it comes from
Fieldora's own product database, not an external MCP server. This connector
still implements `SourceConnector` so the pipeline treats it identically to
the MCP-backed sources; for now it reads from a JSON fixture shaped like
`Signal` records, standing in for a future internal telemetry API/DB query.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from connectors.base import SourceConnector
from domain.models import Signal

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "mock_data" / "accounts"


class PlatformConnector(SourceConnector):
    source_name = "platform"

    def __init__(self, base_dir: Path | str = DEFAULT_DATA_DIR):
        self.base_dir = Path(base_dir)

    def fetch_signals(
        self, account_id: str, since: datetime, until: datetime | None = None
    ) -> list[Signal]:
        path = self.base_dir / account_id / "platform_signals.json"
        if not path.exists():
            return []

        with open(path) as f:
            raw_signals = json.load(f)

        signals = []
        for raw in raw_signals:
            timestamp = datetime.fromisoformat(raw["timestamp"])
            if timestamp < since or (until is not None and timestamp >= until):
                continue
            signals.append(
                Signal(
                    id=raw["id"],
                    source=self.source_name,
                    account_id=account_id,
                    timestamp=timestamp,
                    participants=raw["participants"],
                    content=raw["content"],
                    metadata=raw.get("metadata", {}),
                )
            )
        return signals
