from datetime import datetime

from agents.template_insight_agent import TemplateInsightAgent
from agents.prompt_builder import build_prompt
from agents.snapshot_facts import compute_snapshot_facts
from domain.models import ProcessedSignal, Signal
from pipeline.pipeline import Pipeline
from tests.test_pipeline import load_all_signals, load_helios_context


def _signal(id, source, content, linked_entities):
    return ProcessedSignal(
        signal=Signal(
            id=id,
            source=source,
            account_id="helios_grid",
            timestamp=datetime(2026, 6, 10, 10, 0),
            participants=[],
            content=content,
        ),
        cleaned_content=content,
        is_relevant=True,
        linked_entities=linked_entities,
    )


def test_first_snapshot_is_red_with_both_open_items():
    context = load_helios_context()
    items = Pipeline().run(load_all_signals(), context)
    relevant = Pipeline.relevant_signals(items)

    snapshot = TemplateInsightAgent().generate(
        context=context,
        processed_signals=relevant,
        previous_snapshot=None,
        week_of="2026-06-08",
    )

    assert snapshot.account_id == "helios_grid"
    assert snapshot.week_of == "2026-06-08"
    assert snapshot.context_version == context.version
    assert snapshot.status == "red"  # OI-1 is "open"
    assert any(c.startswith("OI-1") for c in snapshot.open_concerns)
    assert any(c.startswith("OI-2") for c in snapshot.open_concerns)
    assert len(snapshot.risks) == len(context.known_risks)
    assert snapshot.changes_since_last == []  # nothing to diff against yet
    assert any("OI-1" in a for a in snapshot.recommended_actions)
    assert any("OI-2" in a for a in snapshot.recommended_actions)


def test_second_snapshot_resolves_oi1_and_status_improves():
    context = load_helios_context()
    items = Pipeline().run(load_all_signals(), context)
    relevant = Pipeline.relevant_signals(items)

    week1 = TemplateInsightAgent().generate(
        context=context,
        processed_signals=relevant,
        previous_snapshot=None,
        week_of="2026-06-08",
    )
    assert week1.status == "red"

    # Week 2: Sandra confirms compliance reporting is configured (resolves OI-1).
    # OI-2 (data sync delay) remains in_progress -> still amber afterwards.
    week2_signals = [
        _signal(
            id="gm-em-006",
            source="email",
            content="Sandra: The compliance reporting module has been configured and "
            "the first automated filing went out this morning.",
            linked_entities={"open_items": ["OI-1"], "modules": ["compliance_reporting"], "stakeholders": ["Sandra Liu"]},
        ),
    ]

    week2 = TemplateInsightAgent().generate(
        context=context,
        processed_signals=week2_signals,
        previous_snapshot=week1,
        week_of="2026-06-15",
    )

    assert week2.status == "amber"  # OI-1 resolved, OI-2 still in_progress
    assert any(c.startswith("OI-1 resolved") for c in week2.changes_since_last)
    assert "status changed from red to amber" in week2.changes_since_last
    assert not any(c.startswith("OI-1") for c in week2.open_concerns)
    assert any(c.startswith("OI-2") for c in week2.open_concerns)
    # the OI-1 risk should be dropped now that it's resolved
    assert not any("OI-1" in r.description for r in week2.risks)


def test_third_snapshot_resolves_oi2_and_status_goes_green():
    context = load_helios_context()
    items = Pipeline().run(load_all_signals(), context)
    relevant = Pipeline.relevant_signals(items)

    week1 = TemplateInsightAgent().generate(context, relevant, None, "2026-06-08")
    week2_signals = [
        _signal(
            "gm-em-006",
            "email",
            "Sandra: The compliance reporting module has been configured and the first "
            "automated filing went out this morning.",
            {"open_items": ["OI-1"], "modules": ["compliance_reporting"], "stakeholders": ["Sandra Liu"]},
        )
    ]
    week2 = TemplateInsightAgent().generate(context, week2_signals, week1, "2026-06-15")

    week3_signals = [
        _signal(
            "sl-005",
            "slack",
            "Eng team shipped the ERP data sync patch, the delay issue is now fixed.",
            {"open_items": ["OI-2"]},
        )
    ]
    week3 = TemplateInsightAgent().generate(context, week3_signals, week2, "2026-06-22")

    assert week3.status == "green"
    assert week3.open_concerns == []
    assert week3.risks == []
    assert any(c.startswith("OI-2 resolved") for c in week3.changes_since_last)
    assert "status changed from amber to green" in week3.changes_since_last
    assert week3.recommended_actions == []


def test_opportunity_detected_for_unadopted_module():
    context = load_helios_context()

    signals = [
        _signal(
            "pl-010",
            "platform",
            "module_usage_report: compliance_reporting active users increased — Sandra Liu re-engaged this week.",
            {"modules": ["compliance_reporting"], "stakeholders": ["Sandra Liu"]},
        )
    ]

    snapshot = TemplateInsightAgent().generate(context, signals, None, "2026-06-08")

    assert any("compliance_reporting" in o for o in snapshot.opportunities)


def test_build_prompt_includes_context_signals_and_previous_snapshot():
    context = load_helios_context()
    items = Pipeline().run(load_all_signals(), context)
    relevant = Pipeline.relevant_signals(items)

    week1 = TemplateInsightAgent().generate(context, relevant, None, "2026-06-08")
    facts = compute_snapshot_facts(context, relevant[:1], week1)
    prompt = build_prompt(context, relevant[:1], week1, facts, "2026-06-15")

    assert "Helios Grid Energy" in prompt
    assert "Previous Weekly Snapshot" in prompt
    assert week1.summary in prompt
    assert relevant[0].signal.id in prompt
