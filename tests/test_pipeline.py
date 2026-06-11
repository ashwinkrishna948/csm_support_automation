import json
from datetime import datetime
from pathlib import Path

from connectors.mcp.chat_connector import SlackMCPConnector
from connectors.mcp.client import FakeMCPClient
from connectors.mcp.email_connector import EmailMCPConnector
from connectors.platform_connector import PlatformConnector
from domain.models import AccountContext, OpenItem, ProcessedSignal, Stakeholder
from pipeline.normalizer import NormalizationStage
from pipeline.pipeline import Pipeline

CONTEXT_PATH = (
    Path(__file__).resolve().parent.parent
    / "mock_data"
    / "accounts"
    / "helios_grid"
    / "context.json"
)


def load_helios_context() -> AccountContext:
    with open(CONTEXT_PATH) as f:
        raw = json.load(f)
    return AccountContext(
        account_id=raw["account_id"],
        account_name=raw["account_name"],
        tier=raw["tier"],
        csm_owner=raw["csm_owner"],
        go_live_date=raw["go_live_date"],
        modules_licensed=raw["modules_licensed"],
        modules_adopted=raw["modules_adopted"],
        stakeholders=[Stakeholder(**s) for s in raw["stakeholders"]],
        success_criteria=raw["success_criteria"],
        known_risks=raw["known_risks"],
        open_items=[OpenItem(**o) for o in raw["open_items"]],
        version=raw["version"],
        last_updated=raw["last_updated"],
    )


# Week 1 review window: everything up to (but not including) 2026-06-09.
WEEK_1_START = datetime(2026, 1, 1)
WEEK_1_END = datetime(2026, 6, 9)

# Week 2 review window: 2026-06-09 through 2026-06-16.
WEEK_2_START = datetime(2026, 6, 9)
WEEK_2_END = datetime(2026, 6, 16)


def load_all_signals(since: datetime = WEEK_1_START, until: datetime | None = WEEK_1_END):
    mcp_client = FakeMCPClient()
    signals = []
    signals += EmailMCPConnector(mcp_client, "gmail").fetch_signals("helios_grid", since, until)
    signals += SlackMCPConnector(mcp_client).fetch_signals("helios_grid", since, until)
    signals += PlatformConnector().fetch_signals("helios_grid", since, until)
    return signals


def test_normalization_strips_signature_and_quotes():
    context = load_helios_context()
    signals = load_all_signals()

    items = NormalizationStage().process(
        [ProcessedSignal(signal=s, cleaned_content=s.content) for s in signals],
        context,
    )

    escalation = next(i for i in items if i.signal.id == "gm-em-002")
    assert "Maria Chen\nVP Operations" not in escalation.cleaned_content
    assert "On Jun 1, 2026" not in escalation.cleaned_content
    assert escalation.cleaned_content.startswith("Priya,")
    assert escalation.cleaned_content.endswith("Thanks,\nMaria")

    rollout = next(i for i in items if i.signal.id == "gm-em-001")
    assert "Tom Reyes\nField Operations Manager" not in rollout.cleaned_content


def test_full_pipeline_dedup_relevance_and_entity_links():
    context = load_helios_context()
    signals = load_all_signals()

    items = Pipeline().run(signals, context)
    by_id = {i.signal.id: i for i in items}

    # --- deduplication ---
    # mobile rollout: gmail email + slack post about the same thing
    sl_002 = next(i for i in items if i.signal.id.startswith("C_HELIOS-"))
    assert sl_002.duplicate_of == "gm-em-001"

    # compliance escalation: gmail email + internal slack post
    sl_001 = next(i for i in items if i.signal.id.startswith("C_CSTEAM-1780565460"))
    assert sl_001.duplicate_of == "gm-em-002"

    # --- relevance ---
    assert by_id["gm-em-001"].is_relevant is True  # mobile rollout progress
    assert by_id["gm-em-002"].is_relevant is True  # compliance escalation
    assert by_id["gm-em-004"].is_relevant is True  # data sync issue

    assert by_id["gm-em-003"].is_relevant is False  # QBR scheduling logistics
    assert by_id["gm-em-005"].is_relevant is False  # newsletter forward

    office_party = next(i for i in items if "potluck" in i.signal.content)
    assert office_party.is_relevant is False

    # --- entity linking ---
    assert "mobile_workforce" in by_id["gm-em-001"].linked_entities.get("modules", [])
    assert "Tom Reyes" in by_id["gm-em-001"].linked_entities.get("stakeholders", [])

    assert "compliance_reporting" in by_id["gm-em-002"].linked_entities.get("modules", [])
    assert "OI-1" in by_id["gm-em-002"].linked_entities.get("open_items", [])
    assert "Maria Chen" in by_id["gm-em-002"].linked_entities.get("stakeholders", [])
    assert "Sandra Liu" in by_id["gm-em-002"].linked_entities.get("stakeholders", [])

    assert "OI-2" in by_id["gm-em-004"].linked_entities.get("open_items", [])

    # platform telemetry: always relevant, linked via metadata
    assert by_id["pl-001"].is_relevant is True
    assert "compliance_reporting" in by_id["pl-001"].linked_entities.get("modules", [])

    assert by_id["pl-004"].is_relevant is True
    assert "Sandra Liu" in by_id["pl-004"].linked_entities.get("stakeholders", [])


def test_relevant_signals_excludes_duplicates_and_irrelevant():
    context = load_helios_context()
    signals = load_all_signals()

    items = Pipeline().run(signals, context)
    relevant = Pipeline.relevant_signals(items)
    relevant_ids = {i.signal.id for i in relevant}

    # duplicates and irrelevant signals dropped
    assert "gm-em-003" not in relevant_ids  # QBR scheduling
    assert "gm-em-005" not in relevant_ids  # newsletter
    assert not any(i.signal.id.startswith("C_HELIOS-") for i in relevant)  # slack dup of mobile rollout
    assert not any(i.signal.id.startswith("C_CSTEAM-1780565460") for i in relevant)  # slack dup of escalation

    # genuinely relevant, non-duplicate signals retained
    assert "gm-em-001" in relevant_ids
    assert "gm-em-002" in relevant_ids
    assert "gm-em-004" in relevant_ids
    assert "pl-001" in relevant_ids
    assert "pl-002" in relevant_ids
    assert "pl-003" in relevant_ids
    assert "pl-004" in relevant_ids
    # eng response on data sync ticket - relevant, not a duplicate (outside dedup time window)
    assert any(i.signal.id.startswith("C_ENGSUPPORT-") for i in relevant)
