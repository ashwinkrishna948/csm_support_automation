"""Core domain entities shared across the pipeline.

These are intentionally plain data containers (no behavior). Behavior lives
in the connectors / pipeline / agents that operate on them, so new account
types or data sources don't require changes here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Stakeholder:
    name: str
    role: str
    email: str | None = None


@dataclass
class OpenItem:
    id: str
    description: str
    status: str  # "open" | "in_progress" | "resolved"
    owner: str
    raised_date: str  # ISO date


@dataclass
class AccountContext:
    """The stakeholder-agreed baseline understanding of an account.

    Slow-changing and versioned. New Signals are interpreted *against* this,
    not folded directly into it.
    """

    account_id: str
    account_name: str
    tier: str
    csm_owner: str
    go_live_date: str  # ISO date
    modules_licensed: list[str]
    modules_adopted: list[str]
    stakeholders: list[Stakeholder]
    success_criteria: list[str]
    known_risks: list[str]
    open_items: list[OpenItem]
    version: int = 1
    last_updated: str = ""


@dataclass
class Signal:
    """A single atomic raw event from a source system."""

    id: str
    source: str  # "email" | "slack" | "platform"
    account_id: str
    timestamp: datetime
    participants: list[str]
    content: str
    metadata: dict = field(default_factory=dict)


@dataclass
class ProcessedSignal:
    """A Signal after preprocessing — the unit the Insight Agent consumes.

    Pipeline stages mutate these in place as they run: normalization fills
    `cleaned_content`, deduplication sets `duplicate_of`, the relevance
    filter sets `is_relevant`/`relevance_reason`, and entity linking fills
    `linked_entities`.
    """

    signal: Signal
    cleaned_content: str
    is_relevant: bool = True
    relevance_reason: str = ""
    duplicate_of: str | None = None  # id of the Signal this duplicates, if any
    linked_entities: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class Risk:
    description: str
    evidence: str


@dataclass
class WeeklySnapshot:
    """The Insight Agent's structured output for one account/week.

    This is the system's "working memory" — a fixed-shape, bounded-size
    compression of everything material up to this point. The next run
    receives this snapshot (not the raw signal history) as its prior state,
    which is what keeps the agent's input bounded regardless of how many
    weeks have accumulated.
    """

    account_id: str
    week_of: str  # ISO date identifying the run (e.g. start of the review window)
    status: str  # "red" | "amber" | "green"
    summary: str
    key_signals: list[str]
    risks: list[Risk]
    opportunities: list[str]
    open_concerns: list[str]
    changes_since_last: list[str]
    recommended_actions: list[str]
    context_version: int
    generated_at: str  # ISO datetime


@dataclass
class InsightRunRecord:
    """Everything needed to reproduce one Insight Agent run.

    Raw signals for the week are archived separately (cold storage) and
    referenced here by id, rather than embedded — the run record is a small
    pointer/index, not a copy of the data.
    """

    run_id: str
    account_id: str
    week_of: str
    context_version: int
    signal_ids: list[str]
    previous_snapshot_week: str | None
    generated_at: str
