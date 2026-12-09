"""Synchronous Aurora client."""

from __future__ import annotations

import time
from collections.abc import Iterator, Mapping
from types import TracebackType
from typing import TYPE_CHECKING, Any, TypeVar

import httpx

from . import _operations as operations
from ._core import (
    DEFAULT_BASE_URL,
    DEFAULT_MAX_RETRIES,
    DEFAULT_TIMEOUT,
    ClientOptions,
    api_error,
    build_request,
    connection_error,
)
from .models import (
    CallTranscriptResponse,
    CancelSdkRequestInput,
    CancelSdkRequestResponse,
    CreateSdkRequest,
    CreateSdkRequestResponse,
    CreateUserPhoneLinkResponse,
    InitiateUserPhoneLinkRequest,
    ListRequestsResponse,
    ListUserPhoneNumbersResponse,
    RequestDetail,
    RequestListItem,
    SubmitRequestFormResponseRequest,
    SubmitRequestFormResponseResult,
    TriggerUserPhoneLinkResponse,
    ValidateUserPhoneLinkRequest,
    ValidateUserPhoneLinkResponse,
)

if TYPE_CHECKING:
    from typing_extensions import Self

ResultT = TypeVar("ResultT")

_sleep = time.sleep


class Aurora:
    """Synchronous client for the Aurora REST API.

    Connection errors, timeouts, HTTP 408, 429 and 5xx are retried with exponential backoff
    for GET and DELETE calls and for ``create_request``, which always sends an
    ``Idempotency-Key``. Other POST calls are retried only on HTTP 429.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        """Create a client.

        ``api_key`` defaults to the ``AURORA_API_KEY`` environment variable. ``timeout`` (in
        seconds) applies to each attempt. ``max_retries=0`` disables retries.
        """
        self._options = ClientOptions.resolve(api_key, base_url, timeout, max_retries)
        self._http = httpx.Client(**self._options.http_client_settings(), transport=transport)
        self.requests = Requests(self)

    def create_request(
        self,
        body: CreateSdkRequest | Mapping[str, Any],
        idempotency_key: str | None = None,
    ) -> CreateSdkRequestResponse:
        """Start a request.

        Sends ``idempotency_key`` as the ``Idempotency-Key`` header, or a fresh UUID when it is
        None, and reuses it on every retry so the request is created at most once.
        """
        return self._call(operations.create_request(body, idempotency_key))

    def list_requests(
        self, status: str | None = None, limit: int | None = None, offset: int | None = None
    ) -> ListRequestsResponse:
        """Return one page of the project's requests."""
        return self._call(operations.list_requests(status, limit, offset))

    def iter_requests(
        self, status: str | None = None, page_size: int = 50
    ) -> Iterator[RequestListItem]:
        """Yield every request across all pages, fetching ``page_size`` per call."""
        offset = 0
        while True:
            page = self.list_requests(status, limit=page_size, offset=offset)
            yield from page.requests
            offset += len(page.requests)
            if not page.requests or offset >= page.total:
                return

    def cancel_request(
        self, request_id: str, body: CancelSdkRequestInput | Mapping[str, Any] | None = None
    ) -> CancelSdkRequestResponse:
        """Cancel a request that has not finished; retried only on HTTP 429."""
        return self._call(operations.cancel_request(request_id, body))

    def submit_request_response(
        self, request_id: str, body: SubmitRequestFormResponseRequest | Mapping[str, Any]
    ) -> SubmitRequestFormResponseResult:
        """Answer the request's pending form; retried only on HTTP 429."""
        return self._call(operations.submit_request_response(request_id, body))

    def get_request(self, request_id: str) -> RequestDetail:
        """Fetch a request with its status, results, and calls."""
        return self._call(operations.get_request(request_id))

    def get_call_transcript(self, request_id: str, call_id: str) -> CallTranscriptResponse:
        """Fetch the transcript of one call."""
        return self._call(operations.get_call_transcript(request_id, call_id))

    def get_call_recording(
        self, request_id: str, call_id: str, byte_range: str | None = None
    ) -> bytes:
        """Download a call recording; ``byte_range`` (e.g. ``bytes=0-1023``) sets ``Range``."""
        return self._call(operations.get_call_recording(request_id, call_id, byte_range))

    def list_user_phone_numbers(self) -> ListUserPhoneNumbersResponse:
        """List the user phone numbers linked to the project."""
        return self._call(operations.list_user_phone_numbers())

    def initiate_user_phone_link(
        self, body: InitiateUserPhoneLinkRequest | Mapping[str, Any]
    ) -> CreateUserPhoneLinkResponse:
        """Register a phone number and send it a verification code; retried only on 429."""
        return self._call(operations.initiate_user_phone_link(body))

    def trigger_user_phone_link(self, phone_number: str) -> TriggerUserPhoneLinkResponse:
        """Send a new verification code to a phone number; retried only on HTTP 429."""
        return self._call(operations.trigger_user_phone_link(phone_number))

    def validate_user_phone_link(
        self,
        phone_number: str,
        trigger_id: str,
        body: ValidateUserPhoneLinkRequest | Mapping[str, Any],
    ) -> ValidateUserPhoneLinkResponse:
        """Check the verification code and link the number; retried only on HTTP 429."""
        return self._call(operations.validate_user_phone_link(phone_number, trigger_id, body))

    def unlink_user_phone_number(self, phone_number: str) -> None:
        """Unlink a phone number from the project."""
        self._call(operations.unlink_user_phone_number(phone_number))

    def close(self) -> None:
        """Close the underlying HTTP connection pool."""
        self._http.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def __repr__(self) -> str:
        return f"Aurora({self._options.describe()})"

    def _call(self, operation: operations.Operation[ResultT]) -> ResultT:
        request = build_request(self._http, operation)
        attempt = 0
        while True:
            try:
                response = self._http.send(request)
            except httpx.TransportError as exc:
                delay = self._options.retry_delay(operation, attempt, None)
                if delay is None:
                    raise connection_error(exc) from exc
            else:
                if response.is_success:
                    return operation.parse(response)
                delay = self._options.retry_delay(operation, attempt, response)
                if delay is None:
                    raise api_error(response)
            _sleep(delay)
            attempt += 1


class Requests:
    """Request operations grouped as ``client.requests``."""

    def __init__(self, client: Aurora) -> None:
        """Bind the group to ``client``."""
        self._client = client

    def get(self, request_id: str) -> RequestDetail:
        """Fetch a request; same as ``Aurora.get_request``."""
        return self._client.get_request(request_id)
