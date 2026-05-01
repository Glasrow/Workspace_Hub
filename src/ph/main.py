from fastapi import FastAPI

from ph.api.errors import register_exception_handlers
from ph.api.middleware import register_request_middleware
from ph.api.v1.router import router_v1
from ph.core.app_meta import APP_TITLE, APP_VERSION
from ph.core.logging import setup_logging


def create_app() -> FastAPI:
    setup_logging()
    app = FastAPI(title=APP_TITLE, version=APP_VERSION)
    register_exception_handlers(app)
    register_request_middleware(app)
    app.include_router(router_v1, prefix="/api/v1")
    return app

app = create_app()
