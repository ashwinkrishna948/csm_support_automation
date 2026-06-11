"""Deterministic facts about an account/week — shared by every InsightAgent.

These are the parts of a `WeeklySnapshot` that have a *correct* answer given
the context, the previous snapshot, and this week's signals: which open
items got resolved, what `status` follows from that, which risks are still
live, and the standing follow-ups on whatever's still open.

This module is the "preprocessing" half of the agent: every `InsightAgent`
implementation (template-based or LLM-based) is handed the same
`SnapshotFacts` and is only responsible for the narrative on top of them.
It's also the reference `validate_narrative` (in `guardrails.py`) checks
LLM output against — an LLM can't talk its way into a "green" status while
an "open" item is still unresolved.
"""

from __future__ import annotations

from dataclasses import dataclass

from domain.models import AccountContext, OpenItem, ProcessedSignal, Risk, WeeklySnapshot
from pipeline.text_utils import tokenize

# Multi-word phrases rather than bare keywords: open items are often
# *discussed* using words like "configured" or "fixed" while still pending
# (e.g. "can we get a date on when this will be configured?"). Requiring a
# completed-tense phrase avoids treating those as resolutions.
RESOLUTION_PHRASES = [
    "has been resolved",
    "has been configured",
    "has been completed",
    "has been fixed",
    "has been deployed",
    "has been shipped",
    "now configured",
    "now fixed",
    "now resolved",
    "is now live",
    "configured and",
    "shipped the",
    "deployed the",
    "closed out",
]

MIN_RISK_OPEN_ITEM_OVERLAP = 2


@dataclass
class SnapshotFacts:
    status: str
    status_changed_from: str | None
    open_concerns: list[str]
    resolved_this_week: set[str]
    carried_risks: list[Risk]
    recommended_actions: list[str]


def compute_snapshot_facts(
    context: AccountContext,
    processed_signals: list[ProcessedSignal],
    previous_snapshot: WeeklySnapshot | None,
) -> SnapshotFacts:
    resolved_this_week = _resolved_open_items(processed_signals)
    open_concerns = _update_open_concerns(context, previous_snapshot, resolved_this_week)
    status = _compute_status(context, open_concerns)

    status_changed_from = None
    if previous_snapshot is not None and previous_snapshot.status != status:
        status_changed_from = previous_snapshot.status

    carried_risks = _carry_forward_risks(context, previous_snapshot, resolved_this_week)
    recommended_actions = _recommend_actions(context, open_concerns)

    return SnapshotFacts(
        status=status,
        status_changed_from=status_changed_from,
        open_concerns=open_concerns,
        resolved_this_week=resolved_this_week,
        carried_risks=carried_risks,
        recommended_actions=recommended_actions,
    )


def _resolved_open_items(processed_signals: list[ProcessedSignal]) -> set[str]:
    resolved = set()
    for item in processed_signals:
        linked_open_items = item.linked_entities.get("open_items", [])
        if not linked_open_items:
            continue
        content = item.cleaned_content.lower()
        if any(phrase in content for phrase in RESOLUTION_PHRASES):
            resolved.update(linked_open_items)
    return resolved


def _update_open_concerns(
    context: AccountContext,
    previous_snapshot: WeeklySnapshot | None,
    resolved_this_week: set[str],
) -> list[str]:
    if previous_snapshot is not None:
        carried = list(previous_snapshot.open_concerns)
    else:
        carried = [
            f"{oi.id}: {oi.description}" for oi in context.open_items if oi.status != "resolved"
        ]

    return [c for c in carried if c.split(":")[0].strip() not in resolved_this_week]


def _compute_status(context: AccountContext, open_concerns: list[str]) -> str:
    if not open_concerns:
        return "green"

    remaining_ids = {c.split(":")[0].strip() for c in open_concerns}
    statuses = {oi.status for oi in context.open_items if oi.id in remaining_ids}

    if "open" in statuses:
        return "red"
    if "in_progress" in statuses:
        return "amber"
    return "green"


def _related_open_item(risk_text: str, open_items: list[OpenItem]) -> OpenItem | None:
    """Best-effort link from a free-text known risk to an open item, via
    token overlap (same heuristic style as the entity linker)."""
    risk_tokens = tokenize(risk_text)
    best, best_overlap = None, 0
    for oi in open_items:
        overlap = len(risk_tokens & tokenize(oi.description))
        if overlap > best_overlap:
            best, best_overlap = oi, overlap
    return best if best_overlap >= MIN_RISK_OPEN_ITEM_OVERLAP else None


def _carry_forward_risks(
    context: AccountContext,
    previous_snapshot: WeeklySnapshot | None,
    resolved_this_week: set[str],
) -> list[Risk]:
    if previous_snapshot is not None:
        return [
            r
            for r in previous_snapshot.risks
            if not any(f"related: {oi_id}" in r.evidence for oi_id in resolved_this_week)
        ]

    risks = []
    for risk_text in context.known_risks:
        related = _related_open_item(risk_text, context.open_items)
        evidence = "documented in account context baseline"
        if related is not None:
            evidence += f" (related: {related.id})"
        risks.append(Risk(description=risk_text, evidence=evidence))
    return risks


def _recommend_actions(context: AccountContext, open_concerns: list[str]) -> list[str]:
    actions = []
    for concern in open_concerns:
        oi_id = concern.split(":")[0].strip()
        oi = next((o for o in context.open_items if o.id == oi_id), None)
        if oi:
            actions.append(f"Follow up with {oi.owner} on {oi.id}: {oi.description}")
    return actions
