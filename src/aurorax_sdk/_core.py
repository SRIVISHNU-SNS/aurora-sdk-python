"""Configuration, retry policy, and error mapping shared by the sync and async clients."""

from __future__ import annotations

import email.utils
import os
import random
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import httpx

from ._operations import Operation
from ._version import __version__
from .errors import (
    APIConnectionError,
    APITimeoutError,
    AuroraAPIError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    InternalServerError,
    NotFoundError,
    PaymentRequiredError,
    PermissionDeniedError,
    RateLimitError,
    UnprocessableEntityError,
)

DEFAULT_BASE_URL = "https://sdk.aurorax.co"
DEFAULT_TIMEOUT = 30.0
DEFAULT_MAX_RETRIES = 2

USER_AGENT = "aurorax-sdk-python/{} python/{}.{}.{}".format(__version__, *sys.version_info[:3])

_MAX_RETRY_AFTER_SECONDS = 60.0
_ERRORS_BY_STATUS: dict[int, type[AuroraAPIError]] = {
    400: BadRequestError,
    401: AuthenticationError,
    402: PaymentRequiredError,
    403: PermissionDeniedError,
    404: NotFoundError,
    409: ConflictError,
    422: UnprocessableEntityError,
    429: RateLimitError,
}


@dataclass(frozen=True)
class ClientOptions:
    api_key: str = field(repr=False)
    base_url: str
    timeout: float
    max_retries: int

    @classmethod
    def resolve(
        cls, api_key: str | None, base_url: str, timeout: float, max_retries: int
    ) -> ClientOptions:
        key = api_key if api_key is not None else os.environ.get("AURORA_API_KEY")
        if not key or not key.strip():
            raise ValueError("Pass api_key or set AURORA_API_KEY.")
        _check_base_url(base_url)
        if timeout <= 0:
            raise ValueError("timeout must be a positive number of seconds.")
        if max_retries < 0:
            raise ValueError("max_retries must not be negative.")
        return cls(key, base_url, timeout, max_retries)

    def describe(self) -> str:
        return (
            f"base_url={self.base_url!r}, timeout={self.timeout!r}, "
            f"max_retries={self.max_retries!r}"
        )

    def http_client_settings(self) -> dict[str, Any]:
        return {
            "base_url": self.base_url,
            "headers": {
                "Authorization": f"Bearer {self.api_key}",
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
            "timeout": self.timeout,
            "follow_redirects": False,
        }

    def retry_delay(
        self, operation: Operation[Any], attempt: int, response: httpx.Response | None
    ) -> float | None:
        """Return the seconds to wait before retrying, or None when the outcome is final.

        ``response`` is None when the attempt failed without an HTTP response.
        """
        if attempt >= self.max_retries or not _is_retryable(operation, response):
            return None
        retry_after = _retry_after_seconds(response)
        if retry_after is not None:
            return retry_after if retry_after <= _MAX_RETRY_AFTER_SECONDS else None
        return min(0.5 * 2.0**attempt, 8.0) * random.uniform(0.75, 1.0)


def build_request(
    http: httpx.Client | httpx.AsyncClient, operation: Operation[Any]
) -> httpx.Request:
    return http.build_request(
        operation.method,
        operation.path,
        params=operation.params,
        json=operation.json,
        headers=operation.headers,
    )


def api_error(response: httpx.Response) -> AuroraAPIError:
    if response.status_code >= 500:
        return InternalServerError(response)
    return _ERRORS_BY_STATUS.get(response.status_code, AuroraAPIError)(response)


def connection_error(exc: httpx.TransportError) -> APIConnectionError:
    if isinstance(exc, httpx.TimeoutException):
        return APITimeoutError(f"Aurora did not respond within the timeout: {exc!r}")
    return APIConnectionError(f"Could not reach Aurora: {exc!r}")


def _check_base_url(base_url: str) -> None:
    try:
        url = httpx.URL(base_url)
    except httpx.InvalidURL as exc:
        raise ValueError(f"Invalid base_url: {base_url!r}") from exc
    if url.scheme not in {"http", "https"} or not url.host:
        raise ValueError(f"base_url must be an http(s) URL, got {base_url!r}")


def _is_retryable(operation: Operation[Any], response: httpx.Response | None) -> bool:
    if response is not None and response.status_code == 429:
        return True
    if not operation.retry_safe:
        return False
    return response is None or response.status_code == 408 or response.status_code >= 500


def _retry_after_seconds(response: httpx.Response | None) -> float | None:
    value = response.headers.get("retry-after") if response is not None else None
    if value is None:
        return None
    seconds = _parse_retry_after(value.strip())
    if seconds is None or not seconds > 0:
        return None
    return seconds


def _parse_retry_after(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        pass
    try:
        moment = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return (moment - datetime.now(timezone.utc)).total_seconds()
