"""Request/response and internal analysis schemas."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


class CommitStats(BaseModel):
    """Per-commit diff statistics from `git show --numstat` / `--shortstat`."""

    files_changed: int = 0
    insertions: int = 0
    deletions: int = 0


class CommitRecord(BaseModel):
    """One commit with metadata, stats, and a bounded diff excerpt for review."""

    sha: str
    short_sha: str
    author_name: str
    author_email: str
    committed_at: datetime
    subject: str
    body: str = ""
    stats: CommitStats = Field(default_factory=CommitStats)
    diff_excerpt: str = ""
    diff_truncated: bool = False


class SessionCluster(BaseModel):
    """Commits grouped by a maximum inter-commit gap (e.g. 90 minutes)."""

    session_id: int
    commits: list[CommitRecord]
    started_at: datetime
    ended_at: datetime


class TimeEstimate(BaseModel):
    """Session-based time estimate with complexity adjustment."""

    raw_session_minutes: float = Field(description="Sum of per-session spans before complexity")
    adjusted_minutes: float = Field(description="After complexity-based adjustment")
    adjusted_hours: float
    sessions: list[SessionCluster]
    methodology: str = Field(
        description="Short explanation of clustering and adjustment for transparency",
    )


class CodeQualityAnalysis(BaseModel):
    """Structured output from the LLM (validated where possible)."""

    summary: str
    overall_score: float = Field(ge=0.0, le=10.0)
    dimensions: dict[str, Any] = Field(
        default_factory=dict,
        description="e.g. readability, structure, error_handling — scores 0-10 and notes",
    )
    strengths: list[str] = Field(default_factory=list)
    risks_and_improvements: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(
        default_factory=list,
        description="Bullet points tying claims to specific commits or diff lines",
    )
    model: str = ""
    prompt_version: str = ""


class GitPullResult(BaseModel):
    """Outcome of `git pull`."""

    success: bool
    stdout: str = ""
    stderr: str = ""
    message: str = ""


class AnalysisRequest(BaseModel):
    """Optional overrides for the analyze endpoint."""

    lookback_days: Optional[int] = Field(default=None, ge=1, le=365)
    git_repo_path: Optional[str] = None
    git_author_email: Optional[str] = None
    session_gap_minutes: Optional[int] = Field(default=None, ge=1, le=24 * 60)
    run_git_pull: bool = Field(default=True, description="Run `git pull` before collecting commits")

    @field_validator("git_repo_path", mode="before")
    @classmethod
    def _empty_to_none(cls, v: Optional[str]) -> Optional[str]:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return v


class AnalysisResponse(BaseModel):
    """Full API response: git pull, commits, time estimate, LLM quality review."""

    repo_path: str
    lookback_days: int
    author_filter: Optional[str]
    git_pull: GitPullResult
    commits: list[CommitRecord]
    time_estimate: TimeEstimate
    code_quality: CodeQualityAnalysis
