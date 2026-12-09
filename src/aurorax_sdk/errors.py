"""Exceptions raised by the Aurora SDK."""

from __future__ import annotations

from typing import Any

import httpx


class AuroraError(Exception):
    """Base class for every error the Aurora SDK raises."""


class APIConnectionError(AuroraError):
    """No HTTP response arrived; the underlying httpx exception is the ``__cause__``."""


class APITimeoutError(APIConnectionError):
    """An attempt exceeded the client's timeout."""


class AuroraAPIError(AuroraError):
    """Aurora answered with a non-2xx status, including an unfollowed 3xx redirect.

    ``detail`` is the ``detail`` member of a JSON body, else the whole JSON body, else the
    raw text. ``correlation_id`` comes from the ``x-correlation-id`` header when present.
    """

    status_code: int
    detail: Any
    correlation_id: str | None
    headers: httpx.Headers

    def __init__(self, response: httpx.Response) -> None:
        """Build the error from Aurora's HTTP response."""
        self.status_code = response.status_code
        self.detail = _detail(response)
        self.correlation_id = response.headers.get("x-correlation-id") or None
        self.headers = response.headers
        message = f"Aurora returned HTTP {self.status_code}: {self.detail}"
        if self.correlation_id:
            message += f" (correlation id {self.correlation_id})"
        super().__init__(message)


class BadRequestError(AuroraAPIError):
    """HTTP 400."""


class AuthenticationError(AuroraAPIError):
    """HTTP 401: the API key is missing, invalid, or revoked."""


class PaymentRequiredError(AuroraAPIError):
    """HTTP 402: organization billing is inactive or past due."""


class PermissionDeniedError(AuroraAPIError):
    """HTTP 403: the project is suspended or the key lacks access."""


class NotFoundError(AuroraAPIError):
    """HTTP 404: the resource does not exist in this project."""


class ConflictError(AuroraAPIError):
    """HTTP 409: the resource is in a conflicting state; never retried."""


class UnprocessableEntityError(AuroraAPIError):
    """HTTP 422: the payload, path, or headers failed validation."""


class RateLimitError(AuroraAPIError):
    """HTTP 429: too many requests."""


class InternalServerError(AuroraAPIError):
    """HTTP 5xx."""


def _detail(response: httpx.Response) -> Any:
    try:
        body = response.json()
    except ValueError:
        return response.text
    if isinstance(body, dict) and "detail" in body:
        return body["detail"]
    return body
