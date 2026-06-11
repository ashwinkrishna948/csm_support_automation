from domain.models import AccountContext, WeeklySnapshot
from reporting.csm_digest import build_csm_digest
from reporting.portfolio_rollup import build_portfolio_rollup
from storage.json_store import JsonContextRepository, JsonSnapshotRepository


def _context(account_id, account_name, csm_owner):
    return AccountContext(
        account_id=account_id,
        account_name=account_name,
        tier="tier_2",
        csm_owner=csm_owner,
        go_live_date="2026-01-01",
        modules_licensed=[],
        modules_adopted=[],
        stakeholders=[],
        success_criteria=[],
        known_risks=[],
        open_items=[],
        version=1,
        last_updated="2026-01-01",
    )


def _snapshot(account_id, status, week_of="2026-06-08"):
    return WeeklySnapshot(
        account_id=account_id,
        week_of=week_of,
        status=status,
        summary=f"{account_id} is {status}",
        key_signals=[],
        risks=[],
        opportunities=[],
        open_concerns=[],
        changes_since_last=[],
        recommended_actions=[],
        context_version=1,
        generated_at="2026-06-08T00:00:00",
    )


def _seed(tmp_path):
    context_repo = JsonContextRepository(data_dir=tmp_path, seed_dir=tmp_path / "no_seed")
    snapshot_repo = JsonSnapshotRepository(data_dir=tmp_path)

    accounts = [
        ("acme_utilities", "Acme Utilities", "Priya Nair", "red"),
        ("helios_grid", "Helios Grid Energy", "Priya Nair", "green"),
        ("north_star_energy", "North Star Energy", "Priya Nair", "amber"),
        ("borealis_power", "Borealis Power", "Jordan Kim", "green"),
    ]
    for account_id, name, csm, status in accounts:
        context_repo.save(_context(account_id, name, csm))
        snapshot_repo.save(_snapshot(account_id, status))

    # one account with a context but no snapshot yet (e.g. brand new)
    context_repo.save(_context("new_account", "New Account", "Jordan Kim"))

    return context_repo, snapshot_repo


def test_csm_digest_filters_and_orders_by_status(tmp_path):
    context_repo, snapshot_repo = _seed(tmp_path)

    digest = build_csm_digest("Priya Nair", context_repo, snapshot_repo)

    assert [e.account_id for e in digest.accounts] == [
        "acme_utilities",
        "north_star_energy",
        "helios_grid",
    ]
    assert digest.accounts[0].status == "red"
    assert digest.accounts[-1].status == "green"

    # Jordan Kim's accounts excluded
    assert all(e.account_id != "borealis_power" for e in digest.accounts)


def test_csm_digest_excludes_accounts_without_snapshot(tmp_path):
    context_repo, snapshot_repo = _seed(tmp_path)

    digest = build_csm_digest("Jordan Kim", context_repo, snapshot_repo)

    assert [e.account_id for e in digest.accounts] == ["borealis_power"]


def test_portfolio_rollup_counts_and_attention_list(tmp_path):
    context_repo, snapshot_repo = _seed(tmp_path)

    rollup = build_portfolio_rollup(context_repo, snapshot_repo)

    assert rollup.status_counts == {"red": 1, "amber": 1, "green": 2}
    assert [e.account_id for e in rollup.accounts_needing_attention] == [
        "acme_utilities",
        "north_star_energy",
    ]
    assert rollup.accounts_without_snapshot == ["new_account"]
