from typing import Any


class DomainError(Exception):
    code = "domain_error"
    message = "Domain error"
    status_code = 400

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: Any | None = None,
    ) -> None:
        self.code = code or self.code
        self.message = message or self.message
        self.status_code = status_code or self.status_code
        self.details = details
        super().__init__(self.message)


class NotFoundError(DomainError):
    code = "not_found"
    message = "Not found"
    status_code = 404


class ConflictError(DomainError):
    code = "conflict"
    message = "Conflict"
    status_code = 409
