from __future__ import annotations

from typing import Any


class Do22Error(Exception):
    """Base exception for do22."""


class HTTPError(Do22Error):
    def __init__(self, status_code: int, message: str, *, body: str = "") -> None:
        super().__init__(f"HTTP {status_code}: {message}")
        self.status_code = status_code
        self.body = body


class APIError(Do22Error):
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


class ParseError(Do22Error):
    """A 22.do HTML page did not have the expected structure."""
