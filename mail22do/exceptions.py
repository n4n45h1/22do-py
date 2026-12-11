from __future__ import annotations

from typing import Any


class Mail22DoError(Exception):
    """Base exception for mail22do."""


class HTTPError(Mail22DoError):
    def __init__(self, status_code: int, message: str, *, body: str = "") -> None:
        super().__init__(f"HTTP {status_code}: {message}")
        self.status_code = status_code
        self.body = body


class APIError(Mail22DoError):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload or {}


class AuthenticationError(APIError):
    """The internal API rejected or required a bearer token."""


class NotFoundError(HTTPError):
    """The requested page or message does not exist."""


class ParseError(Mail22DoError):
    """A 22.do HTML page did not have the expected structure."""
