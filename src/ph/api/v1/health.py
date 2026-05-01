from time import perf_counter

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ph.core.app_meta import APP_NAME, APP_VERSION
from ph.core.db import get_db

router = APIRouter()


@router.get("/health")
def health() -> dict:
    """Simple liveness check.

    Returns basic service status and metadata.
    """

    return {
        "status": "ok",
        "service": APP_NAME,
        "version": APP_VERSION,
    }


@router.get("/ready")
async def ready(db: AsyncSession = Depends(get_db)) -> dict:
    """Check service readiness by verifying database connectivity.

    Args:
        db: Async database session provided by FastAPI via get_db.

    Returns:
        Readiness status with database ping time in milliseconds.
    """

    started_at = perf_counter()
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_ping_ms = int((perf_counter() - started_at) * 1000)
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "service": APP_NAME,
                "version": APP_VERSION,
                "checks": {"db": "fail"},
                "db_ping_ms": db_ping_ms,
            },
        )

    db_ping_ms = int((perf_counter() - started_at) * 1000)
    return {
        "status": "ready",
        "service": APP_NAME,
        "version": APP_VERSION,
        "checks": {"db": "ok"},
        "db_ping_ms": db_ping_ms,
    }
