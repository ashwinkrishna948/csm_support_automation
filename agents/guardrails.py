"""Output guardrails — sanity-check a `SnapshotNarrative` against
`SnapshotFacts` and the signals actually given to the agent.

Applied to *every* `InsightAgent` implementation (template or LLM) inside
`InsightAgent.generate()`. Anything that fails a check is dropped rather
than raising — a guardrail's job is to keep a flawed narrative from
corrupting the snapshot, not to fail the whole run.
"""

from __future__ import annotations

import re

from agents.narrative import SnapshotNarrative
from agents.snapshot_facts import SnapshotFacts
from domain.models import ProcessedSignal

MAX_LIST_ITEMS = 10

_KEY_SIGNAL_ID_RE = re.compile(r"^\[(?P<id>[^\]]+)\]")


def validate_narrative(
    narrative: SnapshotNarrative,
    facts: SnapshotFacts,
    processed_signals: list[ProcessedSignal],
) -> SnapshotNarrative:
    valid_signal_ids = {item.signal.id for item in processed_signals}

    key_signals = [
        ks for ks in narrative.key_signals if _references_known_signal(ks, valid_signal_ids)
    ][:MAX_LIST_ITEMS]

    additional_risks = [
        r
        for r in narrative.additional_risks
        if not _mentions_resolved_open_item(r.description, r.evidence, facts.resolved_this_week)
    ][:MAX_LIST_ITEMS]

    additional_changes = _dedupe_non_empty(narrative.additional_changes)[:MAX_LIST_ITEMS]

    existing_actions = set(facts.recommended_actions)
    additional_recommended_actions = [
        a
        for a in _dedupe_non_empty(narrative.additional_recommended_actions)
        if a not in existing_actions
    ][:MAX_LIST_ITEMS]

    opportunities = _dedupe_non_empty(narrative.opportunities)[:MAX_LIST_ITEMS]

    return SnapshotNarrative(
        summary=narrative.summary.strip(),
        key_signals=key_signals,
        opportunities=opportunities,
        additional_risks=additional_risks,
        additional_changes=additional_changes,
        additional_recommended_actions=additional_recommended_actions,
    )


def _references_known_signal(key_signal: str, valid_signal_ids: set[str]) -> bool:
    match = _KEY_SIGNAL_ID_RE.match(key_signal.strip())
    return bool(match) and match.group("id") in valid_signal_ids


def _mentions_resolved_open_item(description: str, evidence: str, resolved: set[str]) -> bool:
    text = f"{description} {evidence}"
    return any(oi_id in text for oi_id in resolved)


def _dedupe_non_empty(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result = []
    for item in items:
        cleaned = item.strip()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        result.append(cleaned)
    return result
