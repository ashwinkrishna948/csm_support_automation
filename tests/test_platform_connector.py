from datetime import datetime

from connectors.platform_connector import PlatformConnector
from domain.models import Signal


def test_fetch_signals_returns_typed_signals():
    connector = PlatformConnector()

    signals = connector.fetch_signals("helios_grid", since=datetime(2026, 1, 1), until=datetime(2026, 6, 9))

    assert len(signals) == 4
    assert all(isinstance(s, Signal) for s in signals)
    assert all(s.source == "platform" for s in signals)


def test_fetch_signals_unknown_account_returns_empty():
    connector = PlatformConnector()

    signals = connector.fetch_signals("nonexistent_account", since=datetime(2026, 1, 1))

    assert signals == []
