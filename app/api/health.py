"""Health check API for runtime verification."""

from __future__ import annotations

from fastapi import APIRouter

from app.core import get_settings


router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def health_check() -> dict:
    """Return a lightweight health status payload.

    Returns:
        A JSON payload that confirms the backend process is reachable.
    """

    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.app_env,
    }
