"""Application-specific errors."""


class CommitAnalysisError(Exception):
    """Base error for analysis failures."""

    def __init__(self, message: str, detail: str | None = None) -> None:
        super().__init__(message)
        self.detail = detail


class GitOperationError(CommitAnalysisError):
    """Raised when a git subprocess fails or the path is not a repository."""


class OpenAIAnalysisError(CommitAnalysisError):
    """Raised when the OpenAI call fails or returns unusable content."""
