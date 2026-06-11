from datetime import datetime

from connectors.mcp.chat_connector import SlackMCPConnector
from connectors.mcp.client import FakeMCPClient
from connectors.mcp.email_connector import EmailMCPConnector
from domain.models import Signal

# Week 1 review window — excludes the week-2 follow-up fixtures.
WEEK_1_END = datetime(2026, 6, 9)


def test_gmail_connector_parses_messages_into_signals():
    connector = EmailMCPConnector(FakeMCPClient(), provider="gmail")

    signals = connector.fetch_signals("helios_grid", since=datetime(2026, 1, 1), until=WEEK_1_END)

    assert len(signals) == 5
    assert all(isinstance(s, Signal) for s in signals)
    assert all(s.source == "email" for s in signals)
    assert all(s.metadata["provider"] == "gmail" for s in signals)

    escalation = next(s for s in signals if s.id == "gm-em-002")
    assert "maria.chen@heliosgrid.com" in escalation.participants
    assert "sandra.liu@heliosgrid.com" in escalation.participants
    assert escalation.metadata["subject"] == "RE: Compliance reporting status"
    assert escalation.timestamp == datetime(2026, 6, 4, 9, 5, 0)


def test_outlook_connector_parses_messages_into_signals():
    connector = EmailMCPConnector(FakeMCPClient(), provider="outlook")

    signals = connector.fetch_signals("helios_grid", since=datetime(2026, 1, 1), until=WEEK_1_END)

    assert len(signals) == 5
    assert all(s.metadata["provider"] == "outlook" for s in signals)

    escalation = next(s for s in signals if s.id == "ol-em-002")
    assert "maria.chen@heliosgrid.com" in escalation.participants
    assert "sandra.liu@heliosgrid.com" in escalation.participants
    assert escalation.timestamp == datetime(2026, 6, 4, 9, 5, 0)


def test_gmail_and_outlook_normalize_to_equivalent_signals():
    """Both providers carry the same underlying conversation - parsers
    should normalize them to the same shape regardless of provider format."""
    gmail_signals = EmailMCPConnector(FakeMCPClient(), "gmail").fetch_signals(
        "helios_grid", since=datetime(2026, 1, 1), until=WEEK_1_END
    )
    outlook_signals = EmailMCPConnector(FakeMCPClient(), "outlook").fetch_signals(
        "helios_grid", since=datetime(2026, 1, 1), until=WEEK_1_END
    )

    assert len(gmail_signals) == len(outlook_signals)

    gmail_subjects = {s.metadata["subject"] for s in gmail_signals}
    outlook_subjects = {s.metadata["subject"] for s in outlook_signals}
    assert gmail_subjects == outlook_subjects

    gmail_timestamps = sorted(s.timestamp for s in gmail_signals)
    outlook_timestamps = sorted(s.timestamp for s in outlook_signals)
    assert gmail_timestamps == outlook_timestamps


def test_email_connector_respects_since_filter():
    connector = EmailMCPConnector(FakeMCPClient(), provider="gmail")

    signals = connector.fetch_signals("helios_grid", since=datetime(2026, 6, 6), until=WEEK_1_END)

    assert {s.id for s in signals} == {"gm-em-004", "gm-em-005"}


def test_email_connector_unknown_account_returns_empty():
    connector = EmailMCPConnector(FakeMCPClient(), provider="gmail")

    signals = connector.fetch_signals("nonexistent_account", since=datetime(2026, 1, 1))

    assert signals == []


def test_unsupported_provider_raises():
    try:
        EmailMCPConnector(FakeMCPClient(), provider="yahoo")
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_slack_connector_resolves_users_and_channels():
    connector = SlackMCPConnector(FakeMCPClient())

    signals = connector.fetch_signals("helios_grid", since=datetime(2026, 1, 1), until=WEEK_1_END)

    assert len(signals) == 4
    assert all(s.source == "slack" for s in signals)

    escalation = next(s for s in signals if "compliance reporting module" in s.content)
    assert escalation.participants == ["priya.nair@fieldora.com"]
    assert escalation.metadata["channel"] == "cs-team-internal"

    eng_reply = next(s for s in signals if "FG-4471" in s.content)
    assert eng_reply.participants == ["devraj.eng@fieldora.com"]
    assert eng_reply.metadata["channel"] == "eng-support"


def test_slack_connector_respects_since_filter():
    connector = SlackMCPConnector(FakeMCPClient())

    signals = connector.fetch_signals("helios_grid", since=datetime(2026, 6, 5), until=WEEK_1_END)

    assert len(signals) == 2
    assert all(s.timestamp >= datetime(2026, 6, 5) for s in signals)


def test_slack_connector_unknown_account_returns_empty():
    connector = SlackMCPConnector(FakeMCPClient())

    signals = connector.fetch_signals("nonexistent_account", since=datetime(2026, 1, 1))

    assert signals == []
