"""(De)serialization between domain dataclasses and JSON-compatible dicts.

Centralized here so every repository persists the same shapes the same
way — the standardization the rest of the system relies on for
reproducibility.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime

from domain.models import (
    AccountContext,
    InsightRunRecord,
    OpenItem,
    ProcessedSignal,
    Risk,
    Signal,
    Stakeholder,
    WeeklySnapshot,
)


def context_to_dict(context: AccountContext) -> dict:
    return asdict(context)


def context_from_dict(raw: dict) -> AccountContext:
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


def signal_to_dict(signal: Signal) -> dict:
    d = asdict(signal)
    d["timestamp"] = signal.timestamp.isoformat()
    return d


def signal_from_dict(raw: dict) -> Signal:
    return Signal(
        id=raw["id"],
        source=raw["source"],
        account_id=raw["account_id"],
        timestamp=datetime.fromisoformat(raw["timestamp"]),
        participants=raw["participants"],
        content=raw["content"],
        metadata=raw.get("metadata", {}),
    )


def processed_signal_to_dict(item: ProcessedSignal) -> dict:
    return {
        "signal": signal_to_dict(item.signal),
        "cleaned_content": item.cleaned_content,
        "is_relevant": item.is_relevant,
        "relevance_reason": item.relevance_reason,
        "duplicate_of": item.duplicate_of,
        "linked_entities": item.linked_entities,
    }


def processed_signal_from_dict(raw: dict) -> ProcessedSignal:
    return ProcessedSignal(
        signal=signal_from_dict(raw["signal"]),
        cleaned_content=raw["cleaned_content"],
        is_relevant=raw["is_relevant"],
        relevance_reason=raw["relevance_reason"],
        duplicate_of=raw["duplicate_of"],
        linked_entities=raw["linked_entities"],
    )


def snapshot_to_dict(snapshot: WeeklySnapshot) -> dict:
    return asdict(snapshot)


def snapshot_from_dict(raw: dict) -> WeeklySnapshot:
    return WeeklySnapshot(
        account_id=raw["account_id"],
        week_of=raw["week_of"],
        status=raw["status"],
        summary=raw["summary"],
        key_signals=raw["key_signals"],
        risks=[Risk(**r) for r in raw["risks"]],
        opportunities=raw["opportunities"],
        open_concerns=raw["open_concerns"],
        changes_since_last=raw["changes_since_last"],
        recommended_actions=raw["recommended_actions"],
        context_version=raw["context_version"],
        generated_at=raw["generated_at"],
    )


def run_record_to_dict(record: InsightRunRecord) -> dict:
    return asdict(record)


def run_record_from_dict(raw: dict) -> InsightRunRecord:
    return InsightRunRecord(**raw)
