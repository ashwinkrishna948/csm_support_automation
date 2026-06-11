"""Insight Agent abstraction — Template Method + Strategy.

`generate()` is concrete and the same for every implementation:

1. `compute_snapshot_facts` — deterministic facts (status, open_concerns,
   resolved items, carried-forward risks, standing follow-ups). Same inputs
   in, same facts out, every time.
2. `_generate_narrative` (abstract) — the part that varies: summary,
   key_signals, opportunities, and any *additional* risks/changes/actions
   on top of the facts. This is the only thing `TemplateInsightAgent`,
   `ClaudeInsightAgent`, etc. need to implement.
3. `validate_narrative` — output guardrails. Drops anything in the
   narrative that contradicts the facts or references signals that weren't
   part of the input.
4. Assemble the final `WeeklySnapshot` from facts + validated narrative.

"Bounded" inputs throughout: `AccountContext` (long-term memory), the
*previous* `WeeklySnapshot` (working memory), and this week's
`ProcessedSignal`s (new inputs). Full signal history lives in the
`SignalArchiveRepository` (cold storage) and is intentionally not part of
this interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone

from agents.guardrails import validate_narrative
from agents.narrative import SnapshotNarrative
from agents.snapshot_facts import SnapshotFacts, compute_snapshot_facts
from domain.models import AccountContext, ProcessedSignal, WeeklySnapshot


class InsightAgent(ABC):
    def generate(
        self,
        context: AccountContext,
        processed_signals: list[ProcessedSignal],
        previous_snapshot: WeeklySnapshot | None,
        week_of: str,
    ) -> WeeklySnapshot:
        facts = compute_snapshot_facts(context, processed_signals, previous_snapshot)

        narrative = self._generate_narrative(
            context, processed_signals, previous_snapshot, facts, week_of
        )
        narrative = validate_narrative(narrative, facts, processed_signals)

        return self._assemble(context, week_of, facts, narrative)

    @abstractmethod
    def _generate_narrative(
        self,
        context: AccountContext,
        processed_signals: list[ProcessedSignal],
        previous_snapshot: WeeklySnapshot | None,
        facts: SnapshotFacts,
        week_of: str,
    ) -> SnapshotNarrative:
        raise NotImplementedError

    @staticmethod
    def _assemble(
        context: AccountContext,
        week_of: str,
        facts: SnapshotFacts,
        narrative: SnapshotNarrative,
    ) -> WeeklySnapshot:
        changes_since_last: list[str] = []
        for oi_id in sorted(facts.resolved_this_week):
            oi = next((o for o in context.open_items if o.id == oi_id), None)
            description = oi.description if oi else oi_id
            changes_since_last.append(f"{oi_id} resolved: {description}")

        if facts.status_changed_from is not None:
            changes_since_last.append(
                f"status changed from {facts.status_changed_from} to {facts.status}"
            )

        changes_since_last += narrative.additional_changes

        return WeeklySnapshot(
            account_id=context.account_id,
            week_of=week_of,
            status=facts.status,
            summary=narrative.summary,
            key_signals=narrative.key_signals,
            risks=facts.carried_risks + narrative.additional_risks,
            opportunities=narrative.opportunities,
            open_concerns=facts.open_concerns,
            changes_since_last=changes_since_last,
            recommended_actions=facts.recommended_actions + narrative.additional_recommended_actions,
            context_version=context.version,
            generated_at=datetime.now(timezone.utc).isoformat(),
        )
