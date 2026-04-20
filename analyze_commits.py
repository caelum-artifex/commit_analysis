#!/usr/bin/env python3
"""
CLI entry: run `git pull`, analyze the last week of commits, print structured JSON.

Usage:
  export OPENAI_API_KEY=sk-...
  python analyze_commits.py
  python analyze_commits.py --repo /path/to/repo --days 7 --no-pull
"""

from __future__ import annotations

import argparse
import json
import sys

from pydantic import ValidationError

from app.analysis_runner import run_analysis
from app.config import Settings
from app.exceptions import CommitAnalysisError, GitOperationError
from app.models.schemas import AnalysisRequest


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Analyze recent git commits and emit JSON.")
    p.add_argument(
        "--repo",
        type=str,
        default=None,
        help="Git repo path (default: GIT_REPO_PATH or current directory)",
    )
    p.add_argument("--days", type=int, default=None, help="Lookback days (default: settings / 7)")
    p.add_argument("--author", type=str, default=None, help="Author email filter")
    p.add_argument(
        "--no-pull",
        action="store_true",
        help="Skip git pull before analysis",
    )
    p.add_argument(
        "--gap-minutes",
        type=int,
        default=None,
        help="Session gap for clustering (default: 90)",
    )
    return p


def main() -> int:
    args = _build_parser().parse_args()
    try:
        settings = Settings()
    except ValidationError as e:
        print(e, file=sys.stderr)
        print(
            "Hint: set OPENAI_API_KEY and optionally GIT_REPO_PATH in the environment "
            "or a `.env` file.",
            file=sys.stderr,
        )
        return 2

    req = AnalysisRequest(
        lookback_days=args.days,
        git_repo_path=args.repo,
        git_author_email=args.author,
        run_git_pull=not args.no_pull,
        session_gap_minutes=args.gap_minutes,
    )

    try:
        result = run_analysis(settings, req)
    except GitOperationError as e:
        print(json.dumps({"error": str(e), "detail": e.detail}, indent=2), file=sys.stderr)
        return 1
    except CommitAnalysisError as e:
        print(json.dumps({"error": str(e), "detail": e.detail}, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(result.model_dump(mode="json"), indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
