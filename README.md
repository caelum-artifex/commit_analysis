# Commit analysis

Production-style, lightweight service that:

1. Runs `git pull` (optional) in a repository.
2. Collects **your** commits from the last *N* days (default 7), including stats and diff excerpts.
3. Estimates **coding hours** using **session clustering** (default **90-minute** gap between commits) plus a **complexity-based** adjustment from diff size and churn.
4. Sends structured evidence to **OpenAI** for an **evidence-based code quality** review and returns **JSON**.

## Setup

```bash
cd commit_analysis
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env — set OPENAI_API_KEY at minimum
```

## Configuration

| Variable | Purpose |
|----------|---------|
| `OPENAI_API_KEY` | Required. API key for OpenAI. |
| `OPENAI_MODEL` | Chat model (default `gpt-4o-mini`). |
| `GIT_REPO_PATH` | Repository root to analyze (default: current working directory). |
| `GIT_AUTHOR_EMAIL` | If unset, commits are filtered to `git config user.email` in that repo. |
| `SESSION_GAP_MINUTES` | New session if gap between commits exceeds this (default `90`). |
| `LOOKBACK_DAYS` | History window (default `7`). |
| `COMPLEXITY_SCALE` | Strength of complexity adjustment on estimated minutes (default `0.35`). |
| `OPENAI_MAX_DIFF_CHARS_PER_COMMIT` | Per-commit diff cap sent to the model (default `12000`). |

## CLI: `analyze_commits.py`

From the project root (so `app` is importable):

```bash
python analyze_commits.py
python analyze_commits.py --repo /path/to/repo --days 7 --author you@example.com --no-pull
```

Prints a single **structured JSON** document (commits, time estimate, code quality).

## Streamlit UI

From the project root:

```bash
streamlit run streamlit_app.py
```

Open the URL shown in the terminal. Set **OPENAI_API_KEY** in `.env` or use the sidebar key field. Choose repo path, lookback days, author email, session gap, and whether to run `git pull`, then **Run analysis**. Results include quality review, time/sessions, commit table with diff expanders, methodology, and downloadable JSON.

## API server (FastAPI)

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- `GET /health` — liveness.
- `POST /api/v1/analyze` — body optional JSON (`lookback_days`, `git_repo_path`, `git_author_email`, `session_gap_minutes`, `run_git_pull`).

Example:

```bash
curl -s -X POST http://localhost:8000/api/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{"run_git_pull": true, "lookback_days": 7}' | jq .
```

## Methodology notes

- **Sessions**: Commits are ordered by commit time. A gap larger than `SESSION_GAP_MINUTES` starts a new session. Session minutes use the span from first to last commit in the session (capped by `MAX_SESSION_MINUTES`), with a floor for tiny sessions and a small bonus per extra commit in the same session.
- **Complexity adjustment**: A heuristic from lines changed, files touched, and diff “entropy” scales estimated minutes slightly upward for heavier work.
- **LLM prompt**: The system prompt requires **evidence-only** judgments tied to provided SHAs and diff excerpts, and JSON output for downstream use.

## Requirements

- Python 3.10+
- `git` on `PATH`
- A local clone of a GitHub repo (this tool runs normal `git` commands; it does not call the GitHub HTTP API). If the repo has no `origin` or upstream, use `--no-pull` or `run_git_pull: false` so analysis does not fail on `git pull`.
