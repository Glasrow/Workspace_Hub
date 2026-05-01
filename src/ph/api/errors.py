import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.status import HTTP_422_UNPROCESSABLE_ENTITY, HTTP_500_INTERNAL_SERVER_ERROR

from ph.api.constants import REQUEST_ID_HEADER
from ph.core.exceptions import DomainError

logger = logging.getLogger(__name__)


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details: Any | None = None,
) -> JSONResponse:
    payload: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        payload["details"] = details
    return JSONResponse(status_code=status_code, content=payload)


def _with_request_id_header(request: Request, response: JSONResponse) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    if request_id:
        response.headers[REQUEST_ID_HEADER] = str(request_id)
    return response


async def _request_validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    response = _error_response(
        status_code=HTTP_422_UNPROCESSABLE_ENTITY,
        code="validation_error",
        message="Request validation error",
        details=exc.errors(),
    )
    return _with_request_id_header(request, response)


async def _http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    details: Any | None = None
    if isinstance(exc.detail, str):
        message = exc.detail
    else:
        message = "HTTP error"
        details = exc.detail

    response = _error_response(
        status_code=exc.status_code,
        code=f"http_{exc.status_code}",
        message=message,
        details=details,
    )
    return _with_request_id_header(request, response)


async def _domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
    response = _error_response(
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
        details=exc.details,
    )
    return _with_request_id_header(request, response)


async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled server exception")
    response = _error_response(
        status_code=HTTP_500_INTERNAL_SERVER_ERROR,
        code="internal_error",
        message="Internal server error",
    )
    return _with_request_id_header(request, response)


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _request_validation_error_handler)
    app.add_exception_handler(DomainError, _domain_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(Exception, _unhandled_exception_handler)
