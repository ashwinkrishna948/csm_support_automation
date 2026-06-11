"""Weekly run orchestrator — wires connectors, pipeline, agent, and storage
into a single reproducible run for one account/week.

Each call to `run()`:

1. Loads the account's `AccountContext` (long-term memory).
2. Fetches raw signals from every connector for the `[week_start, week_end)`
   window.
3. Runs them through the `Pipeline` (normalize/dedupe/filter/link).
4. Archives *all* processed signals (cold storage — full audit trail, not
   loaded into the agent's prompt).
5. Loads the most recent `WeeklySnapshot` (working memory / prior state).
6. Asks the `InsightAgent` for this week's snapshot, given only: context +
   previous snapshot + this week's relevant signals (bounded input).
7. Persists the new snapshot and an `InsightRunRecord` that indexes exactly
   what went into this run, so it can be reproduced later.
"""

from __future__ import annotations

from datetime import datetime, timezone

from agents.base import InsightAgent
from connectors.base import SourceConnector
from domain.models import InsightRunRecord, WeeklySnapshot
from pipeline.pipeline import Pipeline
from storage.base import (
    ContextRepository,
    RunRecordRepository,
    SignalArchiveRepository,
    SnapshotRepository,
)


class WeeklyRunOrchestrator:
    def __init__(
        self,
        connectors: list[SourceConnector],
        pipeline: Pipeline,
        insight_agent: InsightAgent,
        context_repo: ContextRepository,
        signal_archive_repo: SignalArchiveRepository,
        snapshot_repo: SnapshotRepository,
        run_record_repo: RunRecordRepository,
    ):
        self.connectors = connectors
        self.pipeline = pipeline
        self.insight_agent = insight_agent
        self.context_repo = context_repo
        self.signal_archive_repo = signal_archive_repo
        self.snapshot_repo = snapshot_repo
        self.run_record_repo = run_record_repo

    def run(self, account_id: str, week_start: datetime, week_end: datetime) -> WeeklySnapshot:
        week_of = week_start.date().isoformat()
        context = self.context_repo.get(account_id)

        signals = []
        for connector in self.connectors:
            signals += connector.fetch_signals(account_id, week_start, week_end)

        processed = self.pipeline.run(signals, context)
        self.signal_archive_repo.save(account_id, week_of, processed)

        relevant = Pipeline.relevant_signals(processed)
        previous_snapshot = self.snapshot_repo.get_latest(account_id)

        snapshot = self.insight_agent.generate(
            context=context,
            processed_signals=relevant,
            previous_snapshot=previous_snapshot,
            week_of=week_of,
        )
        self.snapshot_repo.save(snapshot)

        run_record = InsightRunRecord(
            run_id=f"{account_id}-{week_of}",
            account_id=account_id,
            week_of=week_of,
            context_version=context.version,
            signal_ids=[item.signal.id for item in relevant],
            previous_snapshot_week=previous_snapshot.week_of if previous_snapshot else None,
            generated_at=datetime.now(timezone.utc).isoformat(),
        )
        self.run_record_repo.save(run_record)

        return snapshot
