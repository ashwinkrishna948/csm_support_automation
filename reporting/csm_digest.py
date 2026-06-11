"""CSM weekly digest — one CSM's accounts, ranked by attention needed.

Built entirely from persisted `WeeklySnapshot`s (the "working memory"
layer) plus `AccountContext` for naming/ownership — never from raw signals
or full history, keeping report generation cheap regardless of how much
history has accumulated.
"""

from __future__ import annotations

from dataclasses import dataclass

from storage.base import ContextRepository, SnapshotRepository

STATUS_ORDER = {"red": 0, "amber": 1, "green": 2}


@dataclass
class AccountDigestEntry:
    account_id: str
    account_name: str
    status: str
    week_of: str
    summary: str
    changes_since_last: list[str]
    open_concerns: list[str]
    recommended_actions: list[str]


@dataclass
class CSMDigest:
    csm_owner: str
    accounts: list[AccountDigestEntry]


def build_csm_digest(
    csm_owner: str,
    context_repo: ContextRepository,
    snapshot_repo: SnapshotRepository,
) -> CSMDigest:
    entries = []

    for account_id in context_repo.list_account_ids():
        context = context_repo.get(account_id)
        if context.csm_owner != csm_owner:
            continue

        snapshot = snapshot_repo.get_latest(account_id)
        if snapshot is None:
            continue

        entries.append(
            AccountDigestEntry(
                account_id=account_id,
                account_name=context.account_name,
                status=snapshot.status,
                week_of=snapshot.week_of,
                summary=snapshot.summary,
                changes_since_last=snapshot.changes_since_last,
                open_concerns=snapshot.open_concerns,
                recommended_actions=snapshot.recommended_actions,
            )
        )

    entries.sort(key=lambda e: (STATUS_ORDER.get(e.status, 99), e.account_name))
    return CSMDigest(csm_owner=csm_owner, accounts=entries)
