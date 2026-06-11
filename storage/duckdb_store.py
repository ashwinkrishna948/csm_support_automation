"""DuckDB-backed repository implementations.

Same `storage.base` interfaces as `json_store` — the rest of the system
(orchestrator, reporting) is unaffected by which is used. DuckDB is an
embedded, single-file analytical database, which is a better fit than
per-file JSON once reporting needs to aggregate across many accounts/weeks
(e.g. portfolio status trends) via SQL instead of looping in Python.

Each domain object is still stored as a JSON blob (one column) — that keeps
the same standardized (de)serialization from `storage.serialization` as the
single source of truth for shape, while a handful of plain columns
(account_id, week_of, status, ...) are indexed/queryable for aggregation.

Schema:

    contexts(account_id PK, account_name, csm_owner, version, data JSON)
    signal_archive(account_id, week_of, signal_id, source, is_relevant, data JSON)
        PRIMARY KEY (account_id, week_of, signal_id)
    snapshots(account_id, week_of, status, context_version, generated_at, data JSON)
        PRIMARY KEY (account_id, week_of)
    run_records(run_id PK, account_id, week_of, data JSON)
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

from domain.models import AccountContext, InsightRunRecord, ProcessedSignal, WeeklySnapshot
from storage.base import (
    ContextRepository,
    RunRecordRepository,
    SignalArchiveRepository,
    SnapshotRepository,
)
from storage.json_store import DEFAULT_SEED_DIR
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

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "fieldora.duckdb"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS contexts (
    account_id VARCHAR PRIMARY KEY,
    account_name VARCHAR,
    csm_owner VARCHAR,
    version INTEGER,
    data JSON
);

CREATE TABLE IF NOT EXISTS signal_archive (
    account_id VARCHAR,
    week_of VARCHAR,
    signal_id VARCHAR,
    source VARCHAR,
    is_relevant BOOLEAN,
    data JSON,
    PRIMARY KEY (account_id, week_of, signal_id)
);

CREATE TABLE IF NOT EXISTS snapshots (
    account_id VARCHAR,
    week_of VARCHAR,
    status VARCHAR,
    context_version INTEGER,
    generated_at VARCHAR,
    data JSON,
    PRIMARY KEY (account_id, week_of)
);

CREATE TABLE IF NOT EXISTS run_records (
    run_id VARCHAR PRIMARY KEY,
    account_id VARCHAR,
    week_of VARCHAR,
    data JSON
);
"""


class DuckDBStore:
    """Owns the connection and schema. Pass one instance to each repository
    so they share a connection against the same database file."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH, seed_dir: Path | str = DEFAULT_SEED_DIR):
        db_path = Path(db_path)
        if db_path != Path(":memory:"):
            db_path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = duckdb.connect(str(db_path))
        self.connection.execute(_SCHEMA)
        self.seed_dir = Path(seed_dir)


class DuckDBContextRepository(ContextRepository):
    def __init__(self, store: DuckDBStore):
        self.con = store.connection
        self.seed_dir = store.seed_dir

    def get(self, account_id: str) -> AccountContext:
        row = self.con.execute(
            "SELECT data FROM contexts WHERE account_id = ?", [account_id]
        ).fetchone()
        if row is not None:
            return context_from_dict(json.loads(row[0]))

        seed_path = self.seed_dir / account_id / "context.json"
        with open(seed_path) as f:
            return context_from_dict(json.load(f))

    def save(self, context: AccountContext) -> None:
        self.con.execute(
            "INSERT OR REPLACE INTO contexts VALUES (?, ?, ?, ?, ?)",
            [
                context.account_id,
                context.account_name,
                context.csm_owner,
                context.version,
                json.dumps(context_to_dict(context)),
            ],
        )

    def list_account_ids(self) -> list[str]:
        ids = {row[0] for row in self.con.execute("SELECT account_id FROM contexts").fetchall()}
        if self.seed_dir.exists():
            ids.update(p.parent.name for p in self.seed_dir.glob("*/context.json"))
        return sorted(ids)


class DuckDBSignalArchiveRepository(SignalArchiveRepository):
    def __init__(self, store: DuckDBStore):
        self.con = store.connection

    def save(self, account_id: str, week_of: str, items: list[ProcessedSignal]) -> None:
        self.con.execute(
            "DELETE FROM signal_archive WHERE account_id = ? AND week_of = ?",
            [account_id, week_of],
        )
        for item in items:
            self.con.execute(
                "INSERT OR REPLACE INTO signal_archive VALUES (?, ?, ?, ?, ?, ?)",
                [
                    account_id,
                    week_of,
                    item.signal.id,
                    item.signal.source,
                    item.is_relevant,
                    json.dumps(processed_signal_to_dict(item)),
                ],
            )

    def get(self, account_id: str, week_of: str) -> list[ProcessedSignal]:
        rows = self.con.execute(
            "SELECT data FROM signal_archive WHERE account_id = ? AND week_of = ?",
            [account_id, week_of],
        ).fetchall()
        return [processed_signal_from_dict(json.loads(r[0])) for r in rows]


class DuckDBSnapshotRepository(SnapshotRepository):
    def __init__(self, store: DuckDBStore):
        self.con = store.connection

    def save(self, snapshot: WeeklySnapshot) -> None:
        self.con.execute(
            "INSERT OR REPLACE INTO snapshots VALUES (?, ?, ?, ?, ?, ?)",
            [
                snapshot.account_id,
                snapshot.week_of,
                snapshot.status,
                snapshot.context_version,
                snapshot.generated_at,
                json.dumps(snapshot_to_dict(snapshot)),
            ],
        )

    def get(self, account_id: str, week_of: str) -> WeeklySnapshot | None:
        row = self.con.execute(
            "SELECT data FROM snapshots WHERE account_id = ? AND week_of = ?",
            [account_id, week_of],
        ).fetchone()
        return snapshot_from_dict(json.loads(row[0])) if row is not None else None

    def get_latest(self, account_id: str) -> WeeklySnapshot | None:
        row = self.con.execute(
            "SELECT data FROM snapshots WHERE account_id = ? ORDER BY week_of DESC LIMIT 1",
            [account_id],
        ).fetchone()
        return snapshot_from_dict(json.loads(row[0])) if row is not None else None

    def get_all(self, account_id: str) -> list[WeeklySnapshot]:
        rows = self.con.execute(
            "SELECT data FROM snapshots WHERE account_id = ? ORDER BY week_of ASC",
            [account_id],
        ).fetchall()
        return [snapshot_from_dict(json.loads(r[0])) for r in rows]


class DuckDBRunRecordRepository(RunRecordRepository):
    def __init__(self, store: DuckDBStore):
        self.con = store.connection

    def save(self, record: InsightRunRecord) -> None:
        self.con.execute(
            "INSERT OR REPLACE INTO run_records VALUES (?, ?, ?, ?)",
            [record.run_id, record.account_id, record.week_of, json.dumps(run_record_to_dict(record))],
        )

    def get(self, run_id: str) -> InsightRunRecord | None:
        row = self.con.execute(
            "SELECT data FROM run_records WHERE run_id = ?", [run_id]
        ).fetchone()
        return run_record_from_dict(json.loads(row[0])) if row is not None else None
