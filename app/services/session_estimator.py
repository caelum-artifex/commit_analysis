"""Session clustering (gap-based) and complexity-adjusted time estimates."""

from __future__ import annotations

from datetime import timedelta
from typing import Sequence

from app.config import Settings
from app.models.schemas import CommitRecord, SessionCluster, TimeEstimate
from app.services.git_service import rough_diff_entropy


class SessionEstimator:
    """Group commits into sessions and estimate active time with complexity weighting."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def estimate(self, commits: Sequence[CommitRecord]) -> TimeEstimate:
        if not commits:
            return TimeEstimate(
                raw_session_minutes=0.0,
                adjusted_minutes=0.0,
                adjusted_hours=0.0,
                sessions=[],
                methodology=(
                    "No commits in window: zero hours. "
                    "Otherwise commits are sorted by time; a gap greater than "
                    f"{self._settings.session_gap_minutes} minutes starts a new session. "
                    "Raw minutes use the span inside each session (capped), with a floor for tiny "
                    "single-commit sessions. Adjusted minutes scale slightly with diff complexity."
                ),
            )

        ordered = sorted(commits, key=lambda c: c.committed_at)
        gap = timedelta(minutes=self._settings.session_gap_minutes)
        sessions: list[list[CommitRecord]] = []
        current: list[CommitRecord] = [ordered[0]]
        for prev, cur in zip(ordered, ordered[1:]):
            if cur.committed_at - prev.committed_at > gap:
                sessions.append(current)
                current = [cur]
            else:
                current.append(cur)
        sessions.append(current)

        clusters: list[SessionCluster] = []
        raw_total = 0.0
        cap = timedelta(minutes=self._settings.max_session_minutes)
        floor = timedelta(minutes=self._settings.min_session_minutes)

        for idx, group in enumerate(sessions, start=1):
            start = group[0].committed_at
            end = group[-1].committed_at
            span = end - start
            if span <= timedelta(0):
                span_min = floor.total_seconds() / 60.0
            else:
                span_capped = min(span, cap)
                span_min = max(span_capped.total_seconds() / 60.0, floor.total_seconds() / 60.0)

            # Within-session churn: add small time for each extra commit (context switch).
            if len(group) > 1:
                span_min += 3.0 * (len(group) - 1)

            raw_total += span_min
            clusters.append(
                SessionCluster(
                    session_id=idx,
                    commits=list(group),
                    started_at=start,
                    ended_at=end,
                )
            )

        adjusted = self._complexity_adjust(ordered, raw_total)

        methodology = (
            f"Commits ordered by `committed_at`; new session when gap > "
            f"{self._settings.session_gap_minutes} minutes. "
            f"Session minutes = min(session_span, {self._settings.max_session_minutes}m) with a "
            f"{self._settings.min_session_minutes}m floor for point commits, plus 3m per extra "
            f"commit in-session. Adjusted minutes = raw * (1 + scale * normalized_complexity) "
            f"with scale={self._settings.complexity_scale}."
        )

        return TimeEstimate(
            raw_session_minutes=raw_total,
            adjusted_minutes=adjusted,
            adjusted_hours=adjusted / 60.0,
            sessions=clusters,
            methodology=methodology,
        )

    def _complexity_adjust(self, commits: Sequence[CommitRecord], raw_minutes: float) -> float:
        if raw_minutes <= 0:
            return 0.0
        scores: list[float] = []
        for c in commits:
            lines = c.stats.insertions + c.stats.deletions + 1
            files = max(1, c.stats.files_changed)
            ent = rough_diff_entropy(c.diff_excerpt)
            # Normalized heuristic: comparable across commits
            comp = (ent / 8.0) + (lines / 500.0) + (files / 20.0)
            scores.append(min(3.0, comp))
        mean_c = sum(scores) / max(1, len(scores))
        factor = 1.0 + self._settings.complexity_scale * mean_c
        return raw_minutes * factor
