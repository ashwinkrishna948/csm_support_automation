from datetime import datetime

from domain.models import (
    InsightRunRecord,
    ProcessedSignal,
    Risk,
    Signal,
    WeeklySnapshot,
)
from storage.duckdb_store import (
    DuckDBContextRepository,
    DuckDBRunRecordRepository,
    DuckDBSignalArchiveRepository,
    DuckDBSnapshotRepository,
    DuckDBStore,
)


def _store(tmp_path, seed_dir=None):
    return DuckDBStore(db_path=tmp_path / "fieldora.duckdb", seed_dir=seed_dir or (tmp_path / "seed"))


def test_context_repository_falls_back_to_seed(tmp_path):
    seed_context_dir = tmp_path / "seed" / "helios_grid"
    seed_context_dir.mkdir(parents=True)
    (seed_context_dir / "context.json").write_text(
        '{"account_id": "helios_grid", "account_name": "Helios Grid Energy", "tier": "tier_1", '
        '"csm_owner": "Priya Nair", "go_live_date": "2026-03-27", "modules_licensed": [], '
        '"modules_adopted": [], "stakeholders": [], "success_criteria": [], "known_risks": [], '
        '"open_items": [], "version": 1, "last_updated": ""}'
    )

    repo = DuckDBContextRepository(_store(tmp_path))
    context = repo.get("helios_grid")
    assert context.account_name == "Helios Grid Energy"


def test_context_repository_save_and_get_roundtrip(tmp_path):
    seed_context_dir = tmp_path / "seed" / "helios_grid"
    seed_context_dir.mkdir(parents=True)
    (seed_context_dir / "context.json").write_text(
        '{"account_id": "helios_grid", "account_name": "Helios Grid Energy", "tier": "tier_1", '
        '"csm_owner": "Priya Nair", "go_live_date": "2026-03-27", "modules_licensed": [], '
        '"modules_adopted": [], "stakeholders": [], "success_criteria": [], "known_risks": [], '
        '"open_items": [], "version": 1, "last_updated": ""}'
    )

    repo = DuckDBContextRepository(_store(tmp_path))
    context = repo.get("helios_grid")
    context.version = 2
    repo.save(context)

    reloaded = repo.get("helios_grid")
    assert reloaded.version == 2  # managed copy now takes precedence over seed


def test_context_repository_list_account_ids(tmp_path):
    seed_dir = tmp_path / "seed"
    (seed_dir / "helios_grid").mkdir(parents=True)
    (seed_dir / "helios_grid" / "context.json").write_text(
        '{"account_id": "helios_grid", "account_name": "Helios Grid Energy", "tier": "tier_1", '
        '"csm_owner": "Priya Nair", "go_live_date": "2026-03-27", "modules_licensed": [], '
        '"modules_adopted": [], "stakeholders": [], "success_criteria": [], "known_risks": [], '
        '"open_items": [], "version": 1, "last_updated": ""}'
    )

    repo = DuckDBContextRepository(_store(tmp_path))
    context = repo.get("helios_grid")
    context.account_id = "acme_corp"
    repo.save(context)

    assert repo.list_account_ids() == ["acme_corp", "helios_grid"]


def test_signal_archive_roundtrip(tmp_path):
    repo = DuckDBSignalArchiveRepository(_store(tmp_path))
    signal = Signal(
        id="gm-em-001",
        source="email",
        account_id="helios_grid",
        timestamp=datetime(2026, 6, 3, 14, 22),
        participants=["tom.reyes@heliosgrid.com"],
        content="raw content",
        metadata={"subject": "Mobile rollout update"},
    )
    item = ProcessedSignal(
        signal=signal,
        cleaned_content="cleaned content",
        is_relevant=True,
        relevance_reason="mentions tracked topics: mobile, workforce",
        duplicate_of=None,
        linked_entities={"modules": ["mobile_workforce"], "stakeholders": ["Tom Reyes"]},
    )

    repo.save("helios_grid", "2026-06-08", [item])
    reloaded = repo.get("helios_grid", "2026-06-08")

    assert len(reloaded) == 1
    assert reloaded[0].signal.id == "gm-em-001"
    assert reloaded[0].signal.timestamp == datetime(2026, 6, 3, 14, 22)
    assert reloaded[0].linked_entities == {"modules": ["mobile_workforce"], "stakeholders": ["Tom Reyes"]}


def test_signal_archive_unknown_week_returns_empty(tmp_path):
    repo = DuckDBSignalArchiveRepository(_store(tmp_path))
    assert repo.get("helios_grid", "2099-01-01") == []


def test_signal_archive_save_replaces_previous_week(tmp_path):
    store = _store(tmp_path)
    repo = DuckDBSignalArchiveRepository(store)
    signal = Signal(
        id="gm-em-001",
        source="email",
        account_id="helios_grid",
        timestamp=datetime(2026, 6, 3, 14, 22),
        participants=[],
        content="raw content",
    )
    item = ProcessedSignal(signal=signal, cleaned_content="cleaned content")

    repo.save("helios_grid", "2026-06-08", [item])
    repo.save("helios_grid", "2026-06-08", [])

    assert repo.get("helios_grid", "2026-06-08") == []


def test_snapshot_roundtrip_and_latest(tmp_path):
    repo = DuckDBSnapshotRepository(_store(tmp_path))

    week1 = WeeklySnapshot(
        account_id="helios_grid",
        week_of="2026-06-08",
        status="red",
        summary="week 1",
        key_signals=["a"],
        risks=[Risk(description="OI-1 stuck", evidence="still manual")],
        opportunities=[],
        open_concerns=["OI-1: ...", "OI-2: ..."],
        changes_since_last=["first snapshot"],
        recommended_actions=["follow up"],
        context_version=1,
        generated_at="2026-06-08T00:00:00",
    )
    week2 = WeeklySnapshot(
        account_id="helios_grid",
        week_of="2026-06-11",
        status="green",
        summary="week 2",
        key_signals=["b"],
        risks=[],
        opportunities=["adoption up"],
        open_concerns=[],
        changes_since_last=["OI-1 resolved", "status changed from red to green"],
        recommended_actions=[],
        context_version=1,
        generated_at="2026-06-11T00:00:00",
    )

    repo.save(week1)
    repo.save(week2)

    assert repo.get("helios_grid", "2026-06-08").status == "red"
    assert repo.get("helios_grid", "2099-01-01") is None

    latest = repo.get_latest("helios_grid")
    assert latest.week_of == "2026-06-11"
    assert latest.status == "green"

    all_snapshots = repo.get_all("helios_grid")
    assert [s.week_of for s in all_snapshots] == ["2026-06-08", "2026-06-11"]


def test_snapshot_repository_no_snapshots(tmp_path):
    repo = DuckDBSnapshotRepository(_store(tmp_path))
    assert repo.get_latest("nonexistent") is None
    assert repo.get_all("nonexistent") == []


def test_run_record_roundtrip(tmp_path):
    repo = DuckDBRunRecordRepository(_store(tmp_path))
    record = InsightRunRecord(
        run_id="helios_grid-2026-06-08",
        account_id="helios_grid",
        week_of="2026-06-08",
        context_version=1,
        signal_ids=["gm-em-001", "gm-em-002"],
        previous_snapshot_week=None,
        generated_at="2026-06-08T00:00:00",
    )

    repo.save(record)
    reloaded = repo.get("helios_grid-2026-06-08")

    assert reloaded == record


def test_run_record_unknown_id_returns_none(tmp_path):
    repo = DuckDBRunRecordRepository(_store(tmp_path))
    assert repo.get("nonexistent") is None
