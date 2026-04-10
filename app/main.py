"""FastAPI application entrypoint for the shopping-agent backend.

The file intentionally keeps startup logic lightweight at this stage so
the project can evolve module by module without importing unfinished
components too early. Additional routers and lifecycle hooks will be
registered incrementally in later steps.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import chat_router, health_router
from app.core import get_settings


settings = get_settings()


app = FastAPI(
    title=settings.app_name,
    description="Backend service for the shopping guide and knowledge retrieval agent.",
    version="0.1.0",
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(health_router, prefix=settings.api_prefix)
app.include_router(chat_router, prefix=settings.api_prefix)


@app.get("/")
async def root() -> dict:
    """Return a minimal application status payload.

    Returns:
        A JSON payload describing the current backend process state.
    """

    return {
        "name": settings.app_name,
        "environment": settings.app_env,
        "status": "running",
        "api_prefix": settings.api_prefix,
    }
