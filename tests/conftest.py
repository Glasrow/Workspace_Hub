import os
import subprocess
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
IN_DOCKER = Path("/.dockerenv").exists()
DEFAULT_TEST_DATABASE_URL = (
    "postgresql+asyncpg://ph:ph@postgres_test:5432/ph_test"
    if IN_DOCKER
    else "postgresql+asyncpg://ph:ph@localhost:55432/ph_test"
)

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DATABASE_URL", DEFAULT_TEST_DATABASE_URL)
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


def run_test_migrations(db_url: str | None = None) -> None:
    resolved_url = db_url or os.environ.get("DATABASE_URL", DEFAULT_TEST_DATABASE_URL)
    cmd = [sys.executable, "-m", "alembic", "-x", f"dburl={resolved_url}", "upgrade", "head"]
    try:
        subprocess.run(cmd, cwd=ROOT_DIR, check=True)
    except (FileNotFoundError, OSError, subprocess.CalledProcessError) as exc:
        raise RuntimeError(
            "Failed to run alembic migrations for test DB. Ensure dependencies are installed "
            f"and postgres_test is running. Underlying error: {exc}"
        ) from exc


@pytest.fixture(scope="session")
def test_database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_TEST_DATABASE_URL)


@pytest.fixture(scope="session", autouse=True)
def migrated_test_db(test_database_url: str) -> None:
    run_test_migrations(test_database_url)


@pytest_asyncio.fixture(scope="session", loop_scope="session", autouse=True)
async def dispose_engine_after_tests() -> AsyncIterator[None]:
    yield
    from ph.core.db import get_engine

    await get_engine().dispose()


@asynccontextmanager
async def _app_lifespan(app) -> AsyncIterator[None]:
    lifespan_context = getattr(app.router, "lifespan_context", None)
    if lifespan_context is None:
        yield
        return
    async with lifespan_context(app):
        yield


@pytest_asyncio.fixture(loop_scope="session")
async def client() -> AsyncIterator[AsyncClient]:
    try:
        from ph.main import app
    except Exception as exc:
        raise RuntimeError(
            "Cannot import FastAPI app. Expected `from ph.main import app`. Check project entrypoint.") from exc

    transport = ASGITransport(app=app)
    async with _app_lifespan(app):
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
