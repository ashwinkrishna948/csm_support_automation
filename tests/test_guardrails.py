from datetime import datetime

from agents.guardrails import validate_narrative
from agents.narrative import SnapshotNarrative
from agents.snapshot_facts import SnapshotFacts
from domain.models import ProcessedSignal, Risk, Signal


def _processed_signal(signal_id):
    return ProcessedSignal(
        signal=Signal(
            id=signal_id,
            source="email",
            account_id="helios_grid",
            timestamp=datetime(2026, 6, 10, 10, 0),
            participants=[],
            content="content",
        ),
        cleaned_content="content",
    )


def _facts(resolved=None, recommended_actions=None):
    return SnapshotFacts(
        status="green",
        status_changed_from=None,
        open_concerns=[],
        resolved_this_week=resolved or set(),
        carried_risks=[],
        recommended_actions=recommended_actions or [],
    )


def test_key_signals_referencing_unknown_ids_are_dropped():
    processed_signals = [_processed_signal("gm-em-006")]
    narrative = SnapshotNarrative(
        summary="ok",
        key_signals=["[gm-em-006] real signal", "[gm-em-999] hallucinated signal", "no id at all"],
        opportunities=[],
    )

    validated = validate_narrative(narrative, _facts(), processed_signals)

    assert validated.key_signals == ["[gm-em-006] real signal"]


def test_additional_risk_referencing_resolved_open_item_is_dropped():
    processed_signals = []
    narrative = SnapshotNarrative(
        summary="ok",
        key_signals=[],
        opportunities=[],
        additional_risks=[
            Risk(description="OI-1 may resurface", evidence="just in case"),
            Risk(description="ERP integration flaky", evidence="separate issue"),
        ],
    )

    validated = validate_narrative(narrative, _facts(resolved={"OI-1"}), processed_signals)

    assert [r.description for r in validated.additional_risks] == ["ERP integration flaky"]


def test_additional_recommended_actions_deduped_against_facts():
    processed_signals = []
    standing_action = "Follow up with Sandra Liu (Helios IT) on OI-1: Configure Compliance Reporting module"
    narrative = SnapshotNarrative(
        summary="ok",
        key_signals=[],
        opportunities=[],
        additional_recommended_actions=[standing_action, "Schedule QBR for next month"],
    )

    validated = validate_narrative(
        narrative, _facts(recommended_actions=[standing_action]), processed_signals
    )

    assert validated.additional_recommended_actions == ["Schedule QBR for next month"]


def test_lists_are_deduped_and_capped():
    processed_signals = []
    narrative = SnapshotNarrative(
        summary="  ok  ",
        key_signals=[],
        opportunities=["a", "a", "", "  ", "b"] + [f"item-{i}" for i in range(20)],
    )

    validated = validate_narrative(narrative, _facts(), processed_signals)

    assert validated.summary == "ok"
    assert validated.opportunities[:3] == ["a", "b", "item-0"]
    assert len(validated.opportunities) == 10  # MAX_LIST_ITEMS
