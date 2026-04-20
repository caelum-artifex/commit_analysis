"""OpenAI-backed, evidence-based code quality review with JSON output."""

from __future__ import annotations

import json
import re
from typing import Any

from openai import APIError, APITimeoutError, OpenAI, RateLimitError

from app.config import Settings
from app.exceptions import OpenAIAnalysisError
from app.models.schemas import CodeQualityAnalysis, CommitRecord, TimeEstimate


PROMPT_VERSION = "v2-evidence-json-2026-04"

SYSTEM_PROMPT = """You are a senior software engineer reviewing a week's git history for ONE author.

Rules:
- Base every judgment on the provided commit metadata, stats, and diff excerpts only. If evidence is missing, say so and lower confidence — do not invent files or behaviors not shown in the diffs.
- Prefer concrete references: cite short SHAs (7 chars) and mention file paths or diff hunk themes you actually see.
- Be calibrated: a small typo fix should not receive the same praise as a large refactor with tests.
- Consider commit message quality, scope of changes, risk (e.g. wide blast radius), consistency, and obvious bug patterns in diffs.
- Output MUST be a single JSON object matching the schema the user provides. No markdown fences, no prose outside JSON.
"""


def _build_user_prompt(
    commits: list[CommitRecord],
    time_estimate: TimeEstimate,
) -> str:
    payload: dict[str, Any] = {
        "prompt_version": PROMPT_VERSION,
        "time_estimate_summary": {
            "adjusted_hours": round(time_estimate.adjusted_hours, 3),
            "adjusted_minutes": round(time_estimate.adjusted_minutes, 2),
            "raw_session_minutes": round(time_estimate.raw_session_minutes, 2),
            "methodology": time_estimate.methodology,
            "sessions": [
                {
                    "session_id": s.session_id,
                    "start": s.started_at.isoformat(),
                    "end": s.ended_at.isoformat(),
                    "commits": [c.short_sha for c in s.commits],
                }
                for s in time_estimate.sessions
            ],
        },
        "commits": [
            {
                "sha": c.short_sha,
                "full_sha": c.sha,
                "committed_at": c.committed_at.isoformat(),
                "subject": c.subject,
                "body": c.body[:2000],
                "stats": {
                    "files_changed": c.stats.files_changed,
                    "insertions": c.stats.insertions,
                    "deletions": c.stats.deletions,
                },
                "diff_truncated": c.diff_truncated,
                "diff_excerpt": c.diff_excerpt,
            }
            for c in commits
        ],
        "json_schema": {
            "summary": "string — 2-4 sentences",
            "overall_score": "number 0-10",
            "dimensions": "object: keys like readability, structure, testing, commit_hygiene, security_risk — each value {score: 0-10, note: string}",
            "strengths": "array of strings (each references evidence)",
            "risks_and_improvements": "array of strings (actionable)",
            "evidence": "array of strings tying claims to specific commits/diffs",
        },
    }
    return json.dumps(payload, ensure_ascii=False)


def _extract_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    if not text:
        raise OpenAIAnalysisError("Empty model response")
    # If the model wrapped JSON in fences, strip them.
    fence = re.match(r"^```(?:json)?\s*([\s\S]*?)```\s*$", text)
    if fence:
        text = fence.group(1).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise OpenAIAnalysisError("Model did not return valid JSON", detail=str(e)) from e
    if not isinstance(data, dict):
        raise OpenAIAnalysisError("JSON root must be an object")
    return data


class OpenAIService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = OpenAI(api_key=settings.openai_api_key, timeout=settings.openai_timeout_seconds)

    def analyze_quality(
        self,
        commits: list[CommitRecord],
        time_estimate: TimeEstimate,
    ) -> CodeQualityAnalysis:
        user_prompt = _build_user_prompt(commits, time_estimate)
        try:
            completion = self._client.chat.completions.create(
                model=self._settings.openai_model,
                temperature=0.2,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": user_prompt,
                    },
                ],
            )
        except (APIError, APITimeoutError, RateLimitError) as e:
            raise OpenAIAnalysisError("OpenAI request failed", detail=str(e)) from e

        choice = completion.choices[0].message
        raw = (choice.content or "").strip()
        data = _extract_json_object(raw)

        dims_raw = data.get("dimensions") or {}
        if not isinstance(dims_raw, dict):
            dims_raw = {}

        try:
            overall = float(data.get("overall_score", 0.0))
        except (TypeError, ValueError):
            overall = 0.0
        overall = max(0.0, min(10.0, overall))

        return CodeQualityAnalysis(
            summary=str(data.get("summary", "")).strip() or "No summary provided.",
            overall_score=overall,
            dimensions=dims_raw,
            strengths=[str(x) for x in (data.get("strengths") or []) if str(x).strip()],
            risks_and_improvements=[
                str(x) for x in (data.get("risks_and_improvements") or []) if str(x).strip()
            ],
            evidence=[str(x) for x in (data.get("evidence") or []) if str(x).strip()],
            model=self._settings.openai_model,
            prompt_version=PROMPT_VERSION,
        )
