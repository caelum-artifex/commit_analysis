"""Orchestrates git pull, commit collection, time estimation, and OpenAI review."""

from __future__ import annotations

from pathlib import Path

from app.config import Settings
from app.exceptions import CommitAnalysisError, GitOperationError, OpenAIAnalysisError
from app.models.schemas import AnalysisRequest, AnalysisResponse, CodeQualityAnalysis, GitPullResult
from app.services.git_service import GitService
from app.services.openai_service import OpenAIService
from app.services.session_estimator import SessionEstimator


def _resolve_author(repo: Path, git: GitService, settings: Settings, override: str | None) -> str | None:
    if override is not None and override.strip():
        return override.strip()
    if settings.git_author_email and settings.git_author_email.strip():
        return settings.git_author_email.strip()
    return git.get_default_author_email(repo)


def run_analysis(settings: Settings, request: AnalysisRequest | None = None) -> AnalysisResponse:
    """Run full pipeline: optional pull, commits, session hours, LLM quality JSON."""
    req = request or AnalysisRequest()
    repo = Path(req.git_repo_path).resolve() if req.git_repo_path else settings.git_repo_path
    lookback = req.lookback_days if req.lookback_days is not None else settings.lookback_days
    gap = req.session_gap_minutes if req.session_gap_minutes is not None else settings.session_gap_minutes

    # Apply dynamic session gap by mutating a shallow settings clone — SessionEstimator reads session_gap_minutes.
    effective = settings.model_copy(update={"git_repo_path": repo, "lookback_days": lookback, "session_gap_minutes": gap})

    git = GitService(effective)
    git.ensure_repo(repo)

    author = _resolve_author(repo, git, effective, req.git_author_email)
    if not author:
        raise GitOperationError(
            "No author email filter available. Set GIT_AUTHOR_EMAIL or configure "
            "`git config user.email` in this repository (or pass git_author_email in the API/CLI).",
        )

    pull_result = GitPullResult(success=True, message="Skipped (run_git_pull=false).")
    if req.run_git_pull:
        pull_result = git.pull(repo)
        if not pull_result.success:
            raise GitOperationError(
                "git pull failed; fix the repository state or disable run_git_pull.",
                detail=pull_result.stderr or pull_result.stdout,
            )

    try:
        commits = git.collect_commits(
            repo,
            since_days=lookback,
            author_email=author,
            max_diff_chars_per_commit=settings.openai_max_diff_chars_per_commit,
        )
    except GitOperationError:
        raise

    estimator = SessionEstimator(effective)
    time_estimate = estimator.estimate(commits)

    if not commits:
        quality = CodeQualityAnalysis(
            summary="No commits matched the time window and author filter; nothing to review.",
            overall_score=0.0,
            dimensions={},
            strengths=[],
            risks_and_improvements=[
                "Verify lookback_days, repo path, and author email (defaults to `git config user.email`).",
            ],
            evidence=[],
            model=settings.openai_model,
            prompt_version="skipped-empty",
        )
    else:
        try:
            quality = OpenAIService(settings).analyze_quality(commits, time_estimate)
        except OpenAIAnalysisError as e:
            raise CommitAnalysisError(str(e), detail=e.detail) from e

    return AnalysisResponse(
        repo_path=str(repo),
        lookback_days=lookback,
        author_filter=author,
        git_pull=pull_result,
        commits=commits,
        time_estimate=time_estimate,
        code_quality=quality,
    )
