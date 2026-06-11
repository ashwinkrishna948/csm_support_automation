"""JSON file-backed repository implementations.

Layout under `data_dir` (default: `data/accounts/`):

    <account_id>/
        context.json                 # current AccountContext
        signal_archive/<week_of>.json   # ProcessedSignals considered that week (cold storage)
        snapshots/<week_of>.json        # WeeklySnapshot for that week
        runs/<run_id>.json              # InsightRunRecord

`JsonContextRepository` falls back to a seed directory (the original mock
fixture) the first time `get()` is called for an account that has no
managed copy yet.
"""

from __future__ import annotations

import json
from pathlib import Path

from domain.models import AccountContext, InsightRunRecord, ProcessedSignal, WeeklySnapshot
from storage.base import (
    ContextRepository,
    RunRecordRepository,
    SignalArchiveRepository,
    SnapshotRepository,
)
from storage.serialization import (
    context_from_dict,
    context_to_dict,
    processed_signal_from_dict,
    processed_signal_to_dict,
    run_record_from_dict,
    run_record_to_dict,
    snapshot_from_dict,
    snapshot_to_dict,
)

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "accounts"
DEFAULT_SEED_DIR = Path(__file__).resolve().parent.parent / "mock_data" / "accounts"


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def _read_json(path: Path):
    with open(path) as f:
        return json.load(f)


class JsonContextRepository(ContextRepository):
    def __init__(self, data_dir: Path | str = DEFAULT_DATA_DIR, seed_dir: Path | str = DEFAULT_SEED_DIR):
        self.data_dir = Path(data_dir)
        self.seed_dir = Path(seed_dir)

    def get(self, account_id: str) -> AccountContext:
        managed_path = self.data_dir / account_id / "context.json"
        if managed_path.exists():
            return context_from_dict(_read_json(managed_path))

        seed_path = self.seed_dir / account_id / "context.json"
        return context_from_dict(_read_json(seed_path))

    def save(self, context: AccountContext) -> None:
        path = self.data_dir / context.account_id / "context.json"
        _write_json(path, context_to_dict(context))

    def list_account_ids(self) -> list[str]:
        ids = set()
        for base in (self.data_dir, self.seed_dir):
            if not base.exists():
                continue
            for path in base.glob("*/context.json"):
                ids.add(path.parent.name)
        return sorted(ids)


class JsonSignalArchiveRepository(SignalArchiveRepository):
    def __init__(self, data_dir: Path | str = DEFAULT_DATA_DIR):
        self.data_dir = Path(data_dir)

    def save(self, account_id: str, week_of: str, items: list[ProcessedSignal]) -> None:
        path = self.data_dir / account_id / "signal_archive" / f"{week_of}.json"
        _write_json(path, [processed_signal_to_dict(item) for item in items])

    def get(self, account_id: str, week_of: str) -> list[ProcessedSignal]:
        path = self.data_dir / account_id / "signal_archive" / f"{week_of}.json"
        if not path.exists():
            return []
        return [processed_signal_from_dict(raw) for raw in _read_json(path)]


class JsonSnapshotRepository(SnapshotRepository):
    def __init__(self, data_dir: Path | str = DEFAULT_DATA_DIR):
        self.data_dir = Path(data_dir)

    def save(self, snapshot: WeeklySnapshot) -> None:
        path = self.data_dir / snapshot.account_id / "snapshots" / f"{snapshot.week_of}.json"
        _write_json(path, snapshot_to_dict(snapshot))

    def get(self, account_id: str, week_of: str) -> WeeklySnapshot | None:
        path = self.data_dir / account_id / "snapshots" / f"{week_of}.json"
        if not path.exists():
            return None
        return snapshot_from_dict(_read_json(path))

    def get_latest(self, account_id: str) -> WeeklySnapshot | None:
        all_snapshots = self.get_all(account_id)
        if not all_snapshots:
            return None
        return max(all_snapshots, key=lambda s: s.week_of)

    def get_all(self, account_id: str) -> list[WeeklySnapshot]:
        snapshot_dir = self.data_dir / account_id / "snapshots"
        if not snapshot_dir.exists():
            return []
        return [snapshot_from_dict(_read_json(p)) for p in sorted(snapshot_dir.glob("*.json"))]


class JsonRunRecordRepository(RunRecordRepository):
    def __init__(self, data_dir: Path | str = DEFAULT_DATA_DIR):
        self.data_dir = Path(data_dir)

    def save(self, record: InsightRunRecord) -> None:
        path = self.data_dir / record.account_id / "runs" / f"{record.run_id}.json"
        _write_json(path, run_record_to_dict(record))

    def get(self, run_id: str) -> InsightRunRecord | None:
        # run_ids are namespaced by account; search across accounts
        for path in self.data_dir.glob(f"*/runs/{run_id}.json"):
            return run_record_from_dict(_read_json(path))
        return None
