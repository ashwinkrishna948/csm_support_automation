"""Template-based InsightAgent — no LLM required.

Implements only the narrative half (`_generate_narrative`); the
deterministic facts (status, open_concerns, resolved items, risks, standing
actions) come from `SnapshotFacts` via the base class. Used for testing the
orchestration end-to-end without API access, and as the no-LLM fallback.
"""

from __future__ import annotations

from agents.base import InsightAgent
from agents.narrative import SnapshotNarrative
from agents.snapshot_facts import SnapshotFacts
from domain.models import AccountContext, ProcessedSignal, WeeklySnapshot

ADOPTION_KEYWORDS = [
    "re-engaged",
    "increase",
    "increased",
    "up by",
    "onboarded",
    "adopted",
    "active users",
    "ramping up",
]


class TemplateInsightAgent(InsightAgent):
    def _generate_narrative(
        self,
        context: AccountContext,
        processed_signals: list[ProcessedSignal],
        previous_snapshot: WeeklySnapshot | None,
        facts: SnapshotFacts,
        week_of: str,
    ) -> SnapshotNarrative:
        key_signals = [
            f"[{item.signal.id}] [{item.signal.source}] {item.cleaned_content.strip()[:140]}"
            for item in processed_signals
        ]

        opportunities = self._find_opportunities(context, processed_signals)

        summary = self._build_summary(context, facts, processed_signals, week_of)

        return SnapshotNarrative(
            summary=summary,
            key_signals=key_signals,
            opportunities=opportunities,
        )

    @staticmethod
    def _find_opportunities(
        context: AccountContext, processed_signals: list[ProcessedSignal]
    ) -> list[str]:
        opportunities = []
        for item in processed_signals:
            content = item.cleaned_content.lower()
            if not any(keyword in content for keyword in ADOPTION_KEYWORDS):
                continue
            modules = item.linked_entities.get("modules", [])
            for module in modules:
                if module not in context.modules_adopted:
                    opportunities.append(
                        f"Adoption signal for not-yet-adopted module '{module}': "
                        f"{item.cleaned_content.strip()[:120]}"
                    )
                else:
                    opportunities.append(
                        f"Increased engagement with '{module}': {item.cleaned_content.strip()[:120]}"
                    )
        return opportunities

    @staticmethod
    def _build_summary(
        context: AccountContext,
        facts: SnapshotFacts,
        processed_signals: list[ProcessedSignal],
        week_of: str,
    ) -> str:
        parts = [
            f"{context.account_name} is {facts.status} for the week of {week_of}, "
            f"based on {len(processed_signals)} relevant signal(s)."
        ]
        if facts.resolved_this_week:
            parts.append(f"Resolved this week: {', '.join(sorted(facts.resolved_this_week))}.")
        return " ".join(parts)
