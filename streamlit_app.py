"""Streamlit UI for commit analysis (uses the same pipeline as the API/CLI)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from pydantic import ValidationError

from app.analysis_runner import run_analysis
from app.config import Settings
from app.exceptions import CommitAnalysisError, GitOperationError
from app.models.schemas import AnalysisRequest, AnalysisResponse

load_dotenv()


def _ensure_openai_key() -> None:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    override = st.session_state.get("openai_key_override", "").strip()
    if override:
        os.environ["OPENAI_API_KEY"] = override
        return
    if not key:
        st.warning("Set **OPENAI_API_KEY** in `.env` or paste a key below.")
        st.stop()


def _build_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as e:
        st.error("Invalid configuration. Check `.env` and required variables.")
        st.code(str(e))
        st.stop()


def _render_result(result: AnalysisResponse) -> None:
    q = result.code_quality
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Adjusted hours", f"{result.time_estimate.adjusted_hours:.2f}")
    col2.metric("Commits", len(result.commits))
    col3.metric("Overall score", f"{q.overall_score:.1f} / 10")
    col4.metric("Sessions", len(result.time_estimate.sessions))

    st.caption(f"**Repo:** `{result.repo_path}` · **Author:** `{result.author_filter}` · **Window:** last {result.lookback_days} days")

    pull = result.git_pull
    if pull.success:
        st.success(pull.message or "Git pull OK.")
    else:
        st.error(pull.message)

    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        ["Quality review", "Time & sessions", "Commit list", "Methodology", "Raw JSON"],
    )

    with tab1:
        st.markdown(q.summary)
        st.progress(min(1.0, q.overall_score / 10.0))
        st.caption(f"Overall score: **{q.overall_score:.1f}** / 10")
        if q.dimensions:
            st.subheader("Dimensions")
            for name, val in q.dimensions.items():
                if isinstance(val, dict):
                    score = val.get("score", val.get("Score", ""))
                    note = val.get("note", val.get("Note", ""))
                    st.markdown(f"**{name}** — `{score}`  \n{note}")
                else:
                    st.markdown(f"**{name}:** {val}")
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Strengths")
            for s in q.strengths:
                st.markdown(f"- {s}")
        with c2:
            st.subheader("Risks & improvements")
            for r in q.risks_and_improvements:
                st.markdown(f"- {r}")
        if q.evidence:
            st.subheader("Evidence")
            for e in q.evidence:
                st.markdown(f"- {e}")
        st.caption(f"Model: `{q.model}` · Prompt: `{q.prompt_version}`")

    with tab2:
        te = result.time_estimate
        st.markdown(f"**Raw session minutes:** {te.raw_session_minutes:.1f}")
        st.markdown(f"**Adjusted minutes:** {te.adjusted_minutes:.1f} (~ **{te.adjusted_hours:.2f}** h)")
        for s in te.sessions:
            shas = ", ".join(c.short_sha for c in s.commits)
            st.markdown(
                f"**Session {s.session_id}** · {s.started_at.isoformat()} → {s.ended_at.isoformat()}  \n"
                f"Commits: {shas}",
            )

    with tab3:
        if not result.commits:
            st.info("No commits in range.")
        else:
            rows = []
            for c in result.commits:
                rows.append(
                    {
                        "SHA": c.short_sha,
                        "When": c.committed_at.isoformat(),
                        "Subject": c.subject,
                        "Files": c.stats.files_changed,
                        "+": c.stats.insertions,
                        "-": c.stats.deletions,
                        "Truncated": c.diff_truncated,
                    },
                )
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            for c in result.commits:
                with st.expander(f"`{c.short_sha}` {c.subject}"):
                    st.code(c.diff_excerpt or "(no diff)", language="diff")

    with tab4:
        st.markdown(result.time_estimate.methodology)

    with tab5:
        st.download_button(
            "Download JSON",
            data=json.dumps(result.model_dump(mode="json"), indent=2, default=str),
            file_name="commit_analysis.json",
            mime="application/json",
        )
        st.json(json.loads(json.dumps(result.model_dump(mode="json"), default=str)))


def main() -> None:
    st.set_page_config(
        page_title="Commit analysis",
        page_icon="",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.title("Commit analysis")
    st.markdown(
        "Pull (optional), collect recent commits, estimate hours, and run an evidence-based code quality review.",
    )

    with st.sidebar:
        st.header("Parameters")
        st.text_input(
            "OpenAI API key (optional if set in env)",
            type="password",
            key="openai_key_override",
            help="Overrides OPENAI_API_KEY for this session only (not saved).",
        )
        repo_default = str(Path.cwd())
        repo = st.text_input("Repository path", value=repo_default, help="Root of the git repo to analyze.")
        days = st.number_input("Lookback days", min_value=1, max_value=365, value=7, step=1)
        author = st.text_input(
            "Author email (optional)",
            value="",
            help="Leave empty to use GIT_AUTHOR_EMAIL or `git config user.email` in that repo.",
        )
        gap = st.number_input("Session gap (minutes)", min_value=1, max_value=24 * 60, value=90, step=5)
        run_pull = st.checkbox("Run `git pull` first", value=True)
        run = st.button("Run analysis", type="primary", use_container_width=True)

    _ensure_openai_key()

    if run:
        settings = _build_settings()
        req = AnalysisRequest(
            lookback_days=int(days),
            git_repo_path=repo.strip() or None,
            git_author_email=author.strip() or None,
            session_gap_minutes=int(gap),
            run_git_pull=run_pull,
        )
        with st.spinner("Analyzing…"):
            try:
                result = run_analysis(settings, req)
            except GitOperationError as e:
                st.error(str(e))
                if e.detail:
                    st.code(e.detail)
                return
            except CommitAnalysisError as e:
                st.error(str(e))
                if e.detail:
                    st.code(str(e.detail))
                return
        st.session_state["last_result"] = result

    if "last_result" in st.session_state:
        _render_result(st.session_state["last_result"])
    else:
        st.info('Configure the sidebar and click **Run analysis**.')


if __name__ == "__main__":
    main()
