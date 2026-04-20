"""Git operations: pull, log, per-commit stats and diff excerpts."""

from __future__ import annotations

import math
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.config import Settings
from app.exceptions import GitOperationError
from app.models.schemas import CommitRecord, CommitStats, GitPullResult


class GitService:
    """Thin wrapper around git CLI with explicit error handling."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._git = settings.git_binary

    def _run(
        self,
        args: list[str],
        *,
        cwd: Path,
        timeout: float = 180.0,
    ) -> subprocess.CompletedProcess[str]:
        try:
            return subprocess.run(
                [self._git, *args],
                cwd=cwd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except FileNotFoundError as e:
            raise GitOperationError(
                f"Git executable not found: {self._git!r}",
                detail=str(e),
            ) from e
        except subprocess.TimeoutExpired as e:
            raise GitOperationError(
                f"Git command timed out: {' '.join(args)}",
                detail=str(e),
            ) from e

    def ensure_repo(self, repo: Path) -> None:
        git_dir = repo / ".git"
        if not git_dir.exists():
            raise GitOperationError(
                f"Not a git repository: {repo}",
                detail="Expected a `.git` directory at the repository root.",
            )

    def get_default_author_email(self, repo: Path) -> Optional[str]:
        proc = self._run(["config", "user.email"], cwd=repo, timeout=30.0)
        email = (proc.stdout or "").strip()
        return email or None

    def pull(self, repo: Path) -> GitPullResult:
        self.ensure_repo(repo)
        proc = self._run(["pull"], cwd=repo, timeout=300.0)
        ok = proc.returncode == 0
        msg = "Git pull completed." if ok else "Git pull failed."
        return GitPullResult(
            success=ok,
            stdout=(proc.stdout or "").strip(),
            stderr=(proc.stderr or "").strip(),
            message=msg,
        )

    def list_commit_shas(
        self,
        repo: Path,
        *,
        since_days: int,
        author_email: Optional[str],
    ) -> list[str]:
        self.ensure_repo(repo)
        args = [
            "log",
            f"--since={since_days} days ago",
            "--reverse",
            "--pretty=format:%H",
        ]
        if author_email:
            args.insert(1, f"--author={author_email}")

        proc = self._run(args, cwd=repo, timeout=120.0)
        if proc.returncode != 0:
            raise GitOperationError(
                "Failed to list commits.",
                detail=(proc.stderr or proc.stdout or "").strip(),
            )
        text = (proc.stdout or "").strip()
        if not text:
            return []
        return [line.strip() for line in text.splitlines() if line.strip()]

    def _parse_shortstat(self, blob: str) -> CommitStats:
        # e.g. " 3 files changed, 10 insertions(+), 2 deletions(-)"
        files_m = re.search(r"(\d+)\s+files?\s+changed", blob)
        ins_m = re.search(r"(\d+)\s+insertions?\(\+\)", blob)
        del_m = re.search(r"(\d+)\s+deletions?\(-\)", blob)
        return CommitStats(
            files_changed=int(files_m.group(1)) if files_m else 0,
            insertions=int(ins_m.group(1)) if ins_m else 0,
            deletions=int(del_m.group(1)) if del_m else 0,
        )

    def _load_commit(self, repo: Path, sha: str, max_diff_chars: int) -> CommitRecord:
        # Line-separated fields (no NUL — Windows CreateProcess rejects argv with embedded nulls).
        fmt = "%an%n%ae%n%aI%n%s%n%b"
        show_meta = self._run(
            ["show", "-s", f"--format={fmt}", "--no-patch", sha],
            cwd=repo,
            timeout=60.0,
        )
        if show_meta.returncode != 0:
            raise GitOperationError(
                f"Failed to read commit {sha}",
                detail=(show_meta.stderr or "").strip(),
            )
        text = (show_meta.stdout or "").replace("\r\n", "\n")
        parts = text.split("\n", 4)
        if len(parts) < 4:
            raise GitOperationError(
                f"Unexpected git show output for {sha}",
                detail=show_meta.stdout[:500],
            )
        author_name, author_email, date_s, subject = parts[0], parts[1], parts[2], parts[3]
        body = parts[4] if len(parts) > 4 else ""
        committed_at = datetime.fromisoformat(date_s.replace("Z", "+00:00"))

        stat_proc = self._run(
            ["show", "--shortstat", "--pretty=format:", sha],
            cwd=repo,
            timeout=60.0,
        )
        stats = self._parse_shortstat(stat_proc.stdout or "")

        diff_proc = self._run(
            ["show", "--pretty=format:", "--patch", "--no-color", sha],
            cwd=repo,
            timeout=120.0,
        )
        diff_full = diff_proc.stdout or ""
        truncated = len(diff_full) > max_diff_chars
        diff_excerpt = diff_full[:max_diff_chars]
        if truncated:
            diff_excerpt += "\n\n[... diff truncated for analysis ...]\n"

        return CommitRecord(
            sha=sha,
            short_sha=sha[:7],
            author_name=author_name.strip(),
            author_email=author_email.strip(),
            committed_at=committed_at,
            subject=subject.strip(),
            body=(body or "").strip(),
            stats=stats,
            diff_excerpt=diff_excerpt,
            diff_truncated=truncated,
        )

    def collect_commits(
        self,
        repo: Path,
        *,
        since_days: int,
        author_email: Optional[str],
        max_diff_chars_per_commit: int,
    ) -> list[CommitRecord]:
        shas = self.list_commit_shas(repo, since_days=since_days, author_email=author_email)
        commits: list[CommitRecord] = []
        for sha in shas:
            commits.append(
                self._load_commit(
                    repo,
                    sha,
                    max_diff_chars=max_diff_chars_per_commit,
                )
            )
        return commits


def rough_diff_entropy(diff_text: str) -> float:
    """Heuristic 'complexity' from diff size and churn (no AST)."""
    if not diff_text.strip():
        return 0.0
    lines = max(1, diff_text.count("\n"))
    hunk_headers = diff_text.count("@@ ")
    return float(math.log2(1 + lines) + 0.5 * math.log2(1 + hunk_headers))
