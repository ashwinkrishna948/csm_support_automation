"""The narrative half of a `WeeklySnapshot` — the part that's genuinely a
judgment call and where InsightAgent implementations differ (template
strings vs. Claude vs. GPT vs. Gemini).

Everything with a "correct" answer (status, open_concerns, resolved items,
carried-forward risks, standing follow-ups) lives in `SnapshotFacts`
instead. `SnapshotNarrative` only adds *on top of* those facts.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from domain.models import Risk


@dataclass
class SnapshotNarrative:
    summary: str
    key_signals: list[str]  # each formatted "[<signal_id>] <text>"
    opportunities: list[str]
    additional_risks: list[Risk] = field(default_factory=list)
    additional_changes: list[str] = field(default_factory=list)
    additional_recommended_actions: list[str] = field(default_factory=list)
