"""Builds the bounded prompt for `ClaudeInsightAgent` (and other LLM-backed
InsightAgents).

Four sections — this is the enforcement point for the "no context bloat"
requirement: no matter how many weeks of history exist, the prompt size is a
function of (account context size) + (one previous snapshot) + (this week's
signal count) + (deterministic facts, which are themselves bounded), all of
which are bounded by design.

  1. Account context     - long-term memory (slow-changing baseline)
  2. Previous snapshot    - working memory (compressed prior state, or
                            "none" for the first run)
  3. Deterministic facts  - status/open_concerns/resolved items/carried
                            risks/standing actions, already computed; the
                            model should not contradict these
  4. This week's signals  - new inputs (current week's relevant, deduped
                            ProcessedSignals only)

The model is only asked for the *narrative* on top of the facts (see
`agents.narrative.SnapshotNarrative`) — status, open_concerns, resolved
items, etc. are not requested because they're already determined.
"""

from __future__ import annotations

from agents.snapshot_facts import SnapshotFacts
from domain.models import AccountContext, ProcessedSignal, WeeklySnapshot

OUTPUT_INSTRUCTIONS = """\
The facts below (status, open concerns, resolved items, carried-forward
risks, standing recommended actions) are already determined — do not
restate or contradict them. Your job is the narrative on top of them, via
the `submit_snapshot_narrative` tool:

- `summary`: 1-3 sentence executive summary for this week.
- `key_signals`: short references to this week's signals that materially
  informed your summary, formatted exactly as "[<signal_id>] <note>" using
  the signal ids shown below. Signals not listed below will be discarded.
- `opportunities`: positive signals worth calling out (adoption growth,
  re-engagement, expansion potential).
- `additional_risks`: NEW risks not already covered by the carried-forward
  risks below, each with a `description` and `evidence` grounded in this
  week's signals.
- `additional_changes`: notable changes since last week beyond the
  resolved-item/status changes already listed in facts.
- `additional_recommended_actions`: follow-ups beyond the standing actions
  already listed in facts.

Leave any list empty if there's nothing to add. Ground every claim in the
provided signals or context — do not invent events.
"""


def _format_context(context: AccountContext) -> str:
    lines = [
        f"Account: {context.account_name} ({context.account_id})",
        f"Tier: {context.tier}",
        f"CSM: {context.csm_owner}",
        f"Go-live date: {context.go_live_date}",
        f"Modules licensed: {', '.join(context.modules_licensed)}",
        f"Modules adopted: {', '.join(context.modules_adopted)}",
        "Stakeholders:",
    ]
    for s in context.stakeholders:
        lines.append(f"  - {s.name}, {s.role}")

    lines.append("Success criteria:")
    for c in context.success_criteria:
        lines.append(f"  - {c}")

    lines.append(f"Context version: {context.version} (last updated {context.last_updated})")
    return "\n".join(lines)


def _format_previous_snapshot(snapshot: WeeklySnapshot | None) -> str:
    if snapshot is None:
        return "None — this is the first snapshot for this account."

    return (
        f"Week of: {snapshot.week_of}\n"
        f"Status: {snapshot.status}\n"
        f"Summary: {snapshot.summary}"
    )


def _format_facts(facts: SnapshotFacts) -> str:
    lines = [
        f"Status: {facts.status}"
        + (f" (changed from {facts.status_changed_from})" if facts.status_changed_from else ""),
        "Open concerns:",
    ]
    for c in facts.open_concerns:
        lines.append(f"  - {c}")
    if not facts.open_concerns:
        lines.append("  (none)")

    if facts.resolved_this_week:
        lines.append(f"Resolved this week: {', '.join(sorted(facts.resolved_this_week))}")

    lines.append("Carried-forward risks:")
    for r in facts.carried_risks:
        lines.append(f"  - {r.description} (evidence: {r.evidence})")
    if not facts.carried_risks:
        lines.append("  (none)")

    lines.append("Standing recommended actions:")
    for a in facts.recommended_actions:
        lines.append(f"  - {a}")
    if not facts.recommended_actions:
        lines.append("  (none)")

    return "\n".join(lines)


def _format_signals(processed_signals: list[ProcessedSignal]) -> str:
    if not processed_signals:
        return "No new relevant signals this week."

    lines = []
    for item in processed_signals:
        signal = item.signal
        entities = []
        for kind, names in item.linked_entities.items():
            if names:
                entities.append(f"{kind}: {', '.join(names)}")
        entity_str = f" [{'; '.join(entities)}]" if entities else ""
        lines.append(
            f"- id={signal.id} ({signal.source}, {signal.timestamp.isoformat()}){entity_str}\n"
            f"  {item.cleaned_content.strip()}"
        )
    return "\n".join(lines)


def build_prompt(
    context: AccountContext,
    processed_signals: list[ProcessedSignal],
    previous_snapshot: WeeklySnapshot | None,
    facts: SnapshotFacts,
    week_of: str,
) -> str:
    return (
        f"# Account Context\n{_format_context(context)}\n\n"
        f"# Previous Weekly Snapshot\n{_format_previous_snapshot(previous_snapshot)}\n\n"
        f"# Determined Facts (week of {week_of})\n{_format_facts(facts)}\n\n"
        f"# This Week's Signals\n{_format_signals(processed_signals)}\n\n"
        f"# Task\n{OUTPUT_INSTRUCTIONS}"
    )
