"""Asynchronous Aurora client."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Mapping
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

_sleep = asyncio.sleep


class AsyncAurora:
    """Asynchronous client for the Aurora REST API, built on ``httpx.AsyncClient``.

    Connection errors, timeouts, HTTP 408, 429 and 5xx are retried with exponential backoff
    for GET and DELETE calls and for ``create_request``, which always sends an
    ``Idempotency-Key``. Other POST calls are retried only on HTTP 429. Cancelling the
    calling task stops the call at once; it is not retried.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """Create a client.

        ``api_key`` defaults to the ``AURORA_API_KEY`` environment variable. ``timeout`` (in
        seconds) applies to each attempt. ``max_retries=0`` disables retries.
        """
        self._options = ClientOptions.resolve(api_key, base_url, timeout, max_retries)
        self._http = httpx.AsyncClient(**self._options.http_client_settings(), transport=transport)
        self.requests = AsyncRequests(self)

    async def create_request(
        self,
        body: CreateSdkRequest | Mapping[str, Any],
        idempotency_key: str | None = None,
    ) -> CreateSdkRequestResponse:
        """Start a request.

        Sends ``idempotency_key`` as the ``Idempotency-Key`` header, or a fresh UUID when it is
        None, and reuses it on every retry so the request is created at most once.
        """
        return await self._call(operations.create_request(body, idempotency_key))

    async def list_requests(
        self, status: str | None = None, limit: int | None = None, offset: int | None = None
    ) -> ListRequestsResponse:
        """Return one page of the project's requests."""
        return await self._call(operations.list_requests(status, limit, offset))

    async def iter_requests(
        self, status: str | None = None, page_size: int = 50
    ) -> AsyncIterator[RequestListItem]:
        """Yield every request across all pages, fetching ``page_size`` per call."""
        offset = 0
        while True:
            page = await self.list_requests(status, limit=page_size, offset=offset)
            for item in page.requests:
                yield item
            offset += len(page.requests)
            if not page.requests or offset >= page.total:
                return

    async def cancel_request(
        self, request_id: str, body: CancelSdkRequestInput | Mapping[str, Any] | None = None
    ) -> CancelSdkRequestResponse:
        """Cancel a request that has not finished; retried only on HTTP 429."""
        return await self._call(operations.cancel_request(request_id, body))

    async def submit_request_response(
        self, request_id: str, body: SubmitRequestFormResponseRequest | Mapping[str, Any]
    ) -> SubmitRequestFormResponseResult:
        """Answer the request's pending form; retried only on HTTP 429."""
        return await self._call(operations.submit_request_response(request_id, body))

    async def get_request(self, request_id: str) -> RequestDetail:
        """Fetch a request with its status, results, and calls."""
        return await self._call(operations.get_request(request_id))

    async def get_call_transcript(self, request_id: str, call_id: str) -> CallTranscriptResponse:
        """Fetch the transcript of one call."""
        return await self._call(operations.get_call_transcript(request_id, call_id))

    async def get_call_recording(
        self, request_id: str, call_id: str, byte_range: str | None = None
    ) -> bytes:
        """Download a call recording; ``byte_range`` (e.g. ``bytes=0-1023``) sets ``Range``."""
        return await self._call(operations.get_call_recording(request_id, call_id, byte_range))

    async def list_user_phone_numbers(self) -> ListUserPhoneNumbersResponse:
        """List the user phone numbers linked to the project."""
        return await self._call(operations.list_user_phone_numbers())

    async def initiate_user_phone_link(
        self, body: InitiateUserPhoneLinkRequest | Mapping[str, Any]
    ) -> CreateUserPhoneLinkResponse:
        """Register a phone number and send it a verification code; retried only on 429."""
        return await self._call(operations.initiate_user_phone_link(body))

    async def trigger_user_phone_link(self, phone_number: str) -> TriggerUserPhoneLinkResponse:
        """Send a new verification code to a phone number; retried only on HTTP 429."""
        return await self._call(operations.trigger_user_phone_link(phone_number))

    async def validate_user_phone_link(
        self,
        phone_number: str,
        trigger_id: str,
        body: ValidateUserPhoneLinkRequest | Mapping[str, Any],
    ) -> ValidateUserPhoneLinkResponse:
        """Check the verification code and link the number; retried only on HTTP 429."""
        return await self._call(operations.validate_user_phone_link(phone_number, trigger_id, body))

    async def unlink_user_phone_number(self, phone_number: str) -> None:
        """Unlink a phone number from the project."""
        await self._call(operations.unlink_user_phone_number(phone_number))

    async def aclose(self) -> None:
        """Close the underlying HTTP connection pool."""
        await self._http.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.aclose()

    def __repr__(self) -> str:
        return f"AsyncAurora({self._options.describe()})"

    async def _call(self, operation: operations.Operation[ResultT]) -> ResultT:
        request = build_request(self._http, operation)
        attempt = 0
        while True:
            try:
                response = await self._http.send(request)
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
            await _sleep(delay)
            attempt += 1


class AsyncRequests:
    """Request operations grouped as ``client.requests`` on the async client."""

    def __init__(self, client: AsyncAurora) -> None:
        """Bind the group to ``client``."""
        self._client = client

    async def get(self, request_id: str) -> RequestDetail:
        """Fetch a request; same as ``AsyncAurora.get_request``."""
        return await self._client.get_request(request_id)
