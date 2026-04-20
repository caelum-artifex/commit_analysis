"""Commit analysis HTTP routes."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.analysis_runner import run_analysis
from app.config import Settings, get_settings
from app.exceptions import CommitAnalysisError, GitOperationError
from app.models.schemas import AnalysisRequest, AnalysisResponse

router = APIRouter(prefix="/api/v1", tags=["analysis"])


@router.post(
    "/analyze",
    response_model=AnalysisResponse,
    summary="Analyze recent commits (git pull + hours + OpenAI quality JSON)",
)
def analyze_commits(
    body: AnalysisRequest | None = None,
    settings: Settings = Depends(get_settings),
) -> AnalysisResponse:
    try:
        return run_analysis(settings, body or AnalysisRequest())
    except GitOperationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": str(e), "detail": e.detail},
        ) from e
    except CommitAnalysisError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"message": str(e), "detail": e.detail},
        ) from e
