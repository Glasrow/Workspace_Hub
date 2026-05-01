from typing import Any

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    code: str = Field(description="Machine-readable error code")
    message: str = Field(description="Human-readable error message")
    details: Any | None = Field(default=None, description="Optional error details")


VALIDATION_ERROR_EXAMPLE: dict[str, Any] = {
    "code": "validation_error",
    "message": "Request validation error",
    "details": [
        {
            "loc": ["body", "email"],
            "msg": "value is not a valid email address",
        }
    ],
}

HTTP_401_MISSING_REFRESH_COOKIE_EXAMPLE: dict[str, Any] = {
    "code": "http_401",
    "message": "missing refresh cookie",
}

HTTP_401_UNAUTHORIZED_EXAMPLE: dict[str, Any] = {
    "code": "http_401",
    "message": "Not authenticated",
}

PROJECT_NOT_FOUND_EXAMPLE: dict[str, Any] = {
    "code": "project_not_found",
    "message": "Project not found",
}

TASK_NOT_FOUND_EXAMPLE: dict[str, Any] = {
    "code": "task_not_found",
    "message": "Task not found",
}

TASK_CONFLICT_EXAMPLE: dict[str, Any] = {
    "code": "task_conflict",
    "message": "Task conflict",
}


def error_response_doc(description: str, example: dict[str, Any]) -> dict[str, Any]:
    return {
        "model": ErrorResponse,
        "description": description,
        "content": {
            "application/json": {
                "example": example,
            }
        },
    }
