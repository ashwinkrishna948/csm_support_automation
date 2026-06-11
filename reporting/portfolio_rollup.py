"""Portfolio rollup — cross-CSM view across every account.

Same inputs as the CSM digest (latest `WeeklySnapshot` + `AccountContext`
per account), aggregated across the whole portfolio rather than filtered to
one CSM.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from reporting.csm_digest import STATUS_ORDER, AccountDigestEntry
from storage.base import ContextRepository, SnapshotRepository


@dataclass
class PortfolioRollup:
    status_counts: dict[str, int]
    accounts_needing_attention: list[AccountDigestEntry]  # red/amber, sorted
    accounts_without_snapshot: list[str] = field(default_factory=list)


def build_portfolio_rollup(
    context_repo: ContextRepository,
    snapshot_repo: SnapshotRepository,
) -> PortfolioRollup:
    status_counts = {"red": 0, "amber": 0, "green": 0}
    needing_attention: list[AccountDigestEntry] = []
    without_snapshot: list[str] = []

    for account_id in context_repo.list_account_ids():
        context = context_repo.get(account_id)
        snapshot = snapshot_repo.get_latest(account_id)

        if snapshot is None:
            without_snapshot.append(account_id)
            continue

        status_counts[snapshot.status] = status_counts.get(snapshot.status, 0) + 1

        if snapshot.status in ("red", "amber"):
            needing_attention.append(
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

    needing_attention.sort(key=lambda e: (STATUS_ORDER.get(e.status, 99), e.account_name))

    return PortfolioRollup(
        status_counts=status_counts,
        accounts_needing_attention=needing_attention,
        accounts_without_snapshot=sorted(without_snapshot),
    )
