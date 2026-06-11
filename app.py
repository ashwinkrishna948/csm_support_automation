"""Streamlit demo UI for the Fieldora CSM support automation pipeline.

Thin presentation layer over the existing system — every action here is a
direct call into `orchestration`, `reporting`, and `storage`. No business
logic lives in this file.

Run with: streamlit run app.py
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import streamlit as st

from agents.template_insight_agent import TemplateInsightAgent
from connectors.mcp.chat_connector import SlackMCPConnector
from connectors.mcp.client import FakeMCPClient
from connectors.mcp.email_connector import EmailMCPConnector
from connectors.platform_connector import PlatformConnector
from orchestration.weekly_run import WeeklyRunOrchestrator
from pipeline.pipeline import Pipeline
from reporting.csm_digest import build_csm_digest
from reporting.portfolio_rollup import build_portfolio_rollup
from storage.duckdb_store import (
    DuckDBContextRepository,
    DuckDBRunRecordRepository,
    DuckDBSignalArchiveRepository,
    DuckDBSnapshotRepository,
    DuckDBStore,
)
from storage.json_store import (
    DEFAULT_DATA_DIR,
    DEFAULT_SEED_DIR,
    JsonContextRepository,
    JsonRunRecordRepository,
    JsonSignalArchiveRepository,
    JsonSnapshotRepository,
)

DEMO_DATA_DIR = Path(__file__).resolve().parent / "data" / "demo"
DEMO_DB_PATH = DEMO_DATA_DIR / "fieldora.duckdb"

WEEKS = {
    "2026-01-01 → 2026-06-09": (datetime(2026, 1, 1), datetime(2026, 6, 9)),
    "2026-06-09 → 2026-06-16": (datetime(2026, 6, 9), datetime(2026, 6, 16)),
}

STATUS_LABEL = {"red": "\U0001F534 Red", "amber": "\U0001F7E1 Amber", "green": "\U0001F7E2 Green"}
STATUS_RANK = {"red": 0, "amber": 1, "green": 2}

st.set_page_config(page_title="Fieldora CSM Copilot", layout="wide")


@st.cache_resource
def get_repos(backend: str):
    if backend == "JSON":
        return (
            JsonContextRepository(data_dir=DEMO_DATA_DIR / "accounts", seed_dir=DEFAULT_SEED_DIR),
            JsonSignalArchiveRepository(data_dir=DEMO_DATA_DIR / "accounts"),
            JsonSnapshotRepository(data_dir=DEMO_DATA_DIR / "accounts"),
            JsonRunRecordRepository(data_dir=DEMO_DATA_DIR / "accounts"),
        )
    store = DuckDBStore(db_path=DEMO_DB_PATH, seed_dir=DEFAULT_SEED_DIR)
    return (
        DuckDBContextRepository(store),
        DuckDBSignalArchiveRepository(store),
        DuckDBSnapshotRepository(store),
        DuckDBRunRecordRepository(store),
    )


def build_orchestrator(context_repo, signal_archive_repo, snapshot_repo, run_record_repo):
    mcp_client = FakeMCPClient()
    connectors = [
        EmailMCPConnector(mcp_client, "gmail"),
        SlackMCPConnector(mcp_client),
        PlatformConnector(),
    ]
    return WeeklyRunOrchestrator(
        connectors=connectors,
        pipeline=Pipeline(),
        insight_agent=TemplateInsightAgent(),
        context_repo=context_repo,
        signal_archive_repo=signal_archive_repo,
        snapshot_repo=snapshot_repo,
        run_record_repo=run_record_repo,
    )


# --- Sidebar -----------------------------------------------------------

st.sidebar.title("Fieldora CSM Copilot")

backend = st.sidebar.radio("Storage backend", ["JSON", "DuckDB"], help="Both implement the same repository interfaces.")
context_repo, signal_archive_repo, snapshot_repo, run_record_repo = get_repos(backend)

st.sidebar.divider()
st.sidebar.subheader("Run weekly pipeline")

account_ids = context_repo.list_account_ids()
run_account = st.sidebar.selectbox("Account", account_ids)
run_week_label = st.sidebar.selectbox("Week", list(WEEKS.keys()))

if st.sidebar.button("Run", type="primary", use_container_width=True):
    orchestrator = build_orchestrator(context_repo, signal_archive_repo, snapshot_repo, run_record_repo)
    week_start, week_end = WEEKS[run_week_label]
    with st.spinner(f"Running pipeline for {run_account}, week {run_week_label}..."):
        snapshot = orchestrator.run(run_account, week_start, week_end)
    st.sidebar.success(f"Generated snapshot: {snapshot.week_of} → {STATUS_LABEL[snapshot.status]}")

st.sidebar.divider()
if st.sidebar.button("Reset demo data", use_container_width=True):
    import shutil

    st.cache_resource.clear()
    if DEMO_DATA_DIR.exists():
        shutil.rmtree(DEMO_DATA_DIR)
    st.sidebar.success("Demo data cleared.")
    st.rerun()


# --- Main content --------------------------------------------------------

tab_portfolio, tab_account, tab_digest = st.tabs(["Portfolio Rollup", "Account Detail", "CSM Digest"])

with tab_portfolio:
    st.header("Portfolio Rollup")
    rollup = build_portfolio_rollup(context_repo, snapshot_repo)

    cols = st.columns(3)
    cols[0].metric("\U0001F7E2 Green", rollup.status_counts.get("green", 0))
    cols[1].metric("\U0001F7E1 Amber", rollup.status_counts.get("amber", 0))
    cols[2].metric("\U0001F534 Red", rollup.status_counts.get("red", 0))

    st.subheader("Accounts needing attention")
    if not rollup.accounts_needing_attention:
        st.write("None.")
    else:
        for entry in rollup.accounts_needing_attention:
            with st.expander(f"{STATUS_LABEL[entry.status]} — {entry.account_name} (week of {entry.week_of})"):
                st.write(entry.summary)
                if entry.open_concerns:
                    st.markdown("**Open concerns**")
                    for c in entry.open_concerns:
                        st.markdown(f"- {c}")
                if entry.recommended_actions:
                    st.markdown("**Recommended actions**")
                    for a in entry.recommended_actions:
                        st.markdown(f"- {a}")

    if rollup.accounts_without_snapshot:
        st.subheader("No snapshot yet")
        st.write(", ".join(rollup.accounts_without_snapshot))


with tab_account:
    st.header("Account Detail")

    if not account_ids:
        st.write("No accounts found.")
    else:
        selected = st.selectbox("Account", account_ids, key="account_detail_select")
        context = context_repo.get(selected)
        history = snapshot_repo.get_all(selected)

        st.subheader(f"{context.account_name} — {context.tier}, CSM: {context.csm_owner}")

        if not history:
            st.info("No snapshots yet for this account. Run the weekly pipeline from the sidebar.")
        else:
            if len(history) > 1:
                st.line_chart(
                    {"status (0=red, 1=amber, 2=green)": [STATUS_RANK[s.status] for s in history]},
                    x_label="Run #",
                )

            latest = history[-1]
            st.subheader(f"Latest snapshot — week of {latest.week_of}: {STATUS_LABEL[latest.status]}")
            st.write(latest.summary)

            col1, col2 = st.columns(2)

            with col1:
                st.markdown("**Key signals**")
                for s in latest.key_signals:
                    st.markdown(f"- {s}")

                st.markdown("**Open concerns**")
                if latest.open_concerns:
                    for c in latest.open_concerns:
                        st.markdown(f"- {c}")
                else:
                    st.write("None.")

                st.markdown("**Risks**")
                if latest.risks:
                    for r in latest.risks:
                        st.markdown(f"- {r.description} _(evidence: {r.evidence})_")
                else:
                    st.write("None.")

            with col2:
                st.markdown("**Changes since last week**")
                if latest.changes_since_last:
                    for c in latest.changes_since_last:
                        st.markdown(f"- {c}")
                else:
                    st.write("None.")

                st.markdown("**Opportunities**")
                if latest.opportunities:
                    for o in latest.opportunities:
                        st.markdown(f"- {o}")
                else:
                    st.write("None.")

                st.markdown("**Recommended actions**")
                if latest.recommended_actions:
                    for a in latest.recommended_actions:
                        st.markdown(f"- {a}")
                else:
                    st.write("None.")

            with st.expander("Snapshot history"):
                for snap in reversed(history):
                    st.markdown(f"**{snap.week_of}** — {STATUS_LABEL[snap.status]}: {snap.summary}")


with tab_digest:
    st.header("CSM Digest")

    csm_owners = sorted({context_repo.get(a).csm_owner for a in account_ids})
    if not csm_owners:
        st.write("No accounts found.")
    else:
        selected_csm = st.selectbox("CSM", csm_owners)
        digest = build_csm_digest(selected_csm, context_repo, snapshot_repo)

        if not digest.accounts:
            st.info("No snapshots yet for this CSM's accounts.")
        else:
            for entry in digest.accounts:
                with st.expander(f"{STATUS_LABEL[entry.status]} — {entry.account_name} (week of {entry.week_of})"):
                    st.write(entry.summary)
                    if entry.changes_since_last:
                        st.markdown("**Changes since last week**")
                        for c in entry.changes_since_last:
                            st.markdown(f"- {c}")
                    if entry.open_concerns:
                        st.markdown("**Open concerns**")
                        for c in entry.open_concerns:
                            st.markdown(f"- {c}")
                    if entry.recommended_actions:
                        st.markdown("**Recommended actions**")
                        for a in entry.recommended_actions:
                            st.markdown(f"- {a}")
