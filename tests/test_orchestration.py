from connectors.mcp.chat_connector import SlackMCPConnector
from connectors.mcp.client import FakeMCPClient
from connectors.mcp.email_connector import EmailMCPConnector
from connectors.platform_connector import PlatformConnector
from agents.template_insight_agent import TemplateInsightAgent
from orchestration.weekly_run import WeeklyRunOrchestrator
from pipeline.pipeline import Pipeline
from storage.json_store import (
    DEFAULT_SEED_DIR,
    JsonContextRepository,
    JsonRunRecordRepository,
    JsonSignalArchiveRepository,
    JsonSnapshotRepository,
)
from tests.test_pipeline import WEEK_1_END, WEEK_1_START, WEEK_2_END, WEEK_2_START


def _build_orchestrator(data_dir):
    mcp_client = FakeMCPClient()
    connectors = [
        EmailMCPConnector(mcp_client, "gmail"),
        SlackMCPConnector(mcp_client),
        PlatformConnector(),
    ]
    return WeeklyRunOrchestrator(
        connectors=connectors,
        pipeline=Pipeline(),
        insight_agent=TemplateInsightAgent(),
        context_repo=JsonContextRepository(data_dir=data_dir, seed_dir=DEFAULT_SEED_DIR),
        signal_archive_repo=JsonSignalArchiveRepository(data_dir=data_dir),
        snapshot_repo=JsonSnapshotRepository(data_dir=data_dir),
        run_record_repo=JsonRunRecordRepository(data_dir=data_dir),
    )


def test_two_week_run_resolves_open_items_and_status_goes_green(tmp_path):
    orchestrator = _build_orchestrator(tmp_path)

    week1 = orchestrator.run("helios_grid", WEEK_1_START, WEEK_1_END)
    assert week1.week_of == "2026-01-01"
    assert week1.status == "red"
    assert any(c.startswith("OI-1") for c in week1.open_concerns)
    assert any(c.startswith("OI-2") for c in week1.open_concerns)
    assert week1.changes_since_last == []

    week2 = orchestrator.run("helios_grid", WEEK_2_START, WEEK_2_END)
    assert week2.week_of == "2026-06-09"
    assert week2.status == "green"
    assert week2.open_concerns == []
    assert any(c.startswith("OI-1 resolved") for c in week2.changes_since_last)
    assert any(c.startswith("OI-2 resolved") for c in week2.changes_since_last)
    assert "status changed from red to green" in week2.changes_since_last


def test_snapshots_persisted_and_retrievable(tmp_path):
    orchestrator = _build_orchestrator(tmp_path)
    orchestrator.run("helios_grid", WEEK_1_START, WEEK_1_END)
    orchestrator.run("helios_grid", WEEK_2_START, WEEK_2_END)

    all_snapshots = orchestrator.snapshot_repo.get_all("helios_grid")
    assert [s.week_of for s in all_snapshots] == ["2026-01-01", "2026-06-09"]

    latest = orchestrator.snapshot_repo.get_latest("helios_grid")
    assert latest.week_of == "2026-06-09"
    assert latest.status == "green"


def test_run_records_enable_reproduction(tmp_path):
    orchestrator = _build_orchestrator(tmp_path)
    week1 = orchestrator.run("helios_grid", WEEK_1_START, WEEK_1_END)
    week2 = orchestrator.run("helios_grid", WEEK_2_START, WEEK_2_END)

    record1 = orchestrator.run_record_repo.get("helios_grid-2026-01-01")
    record2 = orchestrator.run_record_repo.get("helios_grid-2026-06-09")

    assert record1.previous_snapshot_week is None
    assert record2.previous_snapshot_week == "2026-01-01"

    # The signal_ids on each run record point into the archive for that
    # week — re-fetching them reproduces exactly what the agent saw.
    archived_week1 = orchestrator.signal_archive_repo.get("helios_grid", "2026-01-01")
    archived_ids_week1 = {item.signal.id for item in archived_week1}
    assert set(record1.signal_ids).issubset(archived_ids_week1)

    archived_week2 = orchestrator.signal_archive_repo.get("helios_grid", "2026-06-09")
    archived_ids_week2 = {item.signal.id for item in archived_week2}
    assert set(record2.signal_ids).issubset(archived_ids_week2)

    # gm-em-006 (OI-1 resolution) is among the signals that informed week 2.
    assert "gm-em-006" in record2.signal_ids

    assert record1.context_version == record2.context_version


def test_signal_archive_includes_irrelevant_and_duplicate_signals(tmp_path):
    """Cold storage keeps everything (including dropped/duplicate items) for
    audit, even though the agent only sees `relevant_signals()`."""
    orchestrator = _build_orchestrator(tmp_path)
    orchestrator.run("helios_grid", WEEK_1_START, WEEK_1_END)

    archived = orchestrator.signal_archive_repo.get("helios_grid", "2026-01-01")
    archived_ids = {item.signal.id for item in archived}

    # gm-em-003 (QBR scheduling) and gm-em-005 (newsletter) are irrelevant
    # but still archived.
    assert "gm-em-003" in archived_ids
    assert "gm-em-005" in archived_ids
    assert any(not item.is_relevant for item in archived)
    assert any(item.duplicate_of is not None for item in archived)
