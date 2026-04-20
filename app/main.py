"""FastAPI application entry."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.routers.analysis import router as analysis_router


def create_app() -> FastAPI:
    app = FastAPI(
        title="Commit Analysis API",
        version=__version__,
        description="Pull from GitHub, estimate coding hours (session clustering), "
        "and return evidence-based code quality JSON via OpenAI.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(analysis_router)

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
