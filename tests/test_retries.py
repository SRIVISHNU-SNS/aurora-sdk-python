import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import httpx
import pytest

from aurorax_sdk import (
    APIConnectionError,
    APITimeoutError,
    AsyncAurora,
    ConflictError,
    InternalServerError,
    RateLimitError,
)

OK = httpx.Response(200, json={"phone_numbers": []})
CREATED = httpx.Response(
    202, json={"request_id": "req_1", "status": "processing", "created_at": "2026-12-01T12:00:00Z"}
)
CANCELLED = httpx.Response(
    200, json={"request_id": "req_1", "status": "cancelled", "cancelled_at": "2026-12-01T12:00:00Z"}
)
CREATE_BODY = {"objective": "Check hours", "user_details": {"phone_number": "+1", "full_name": "S"}}


async def test_get_is_retried_after_503_with_jittered_backoff(call, server, sleeps):
    server.reply(httpx.Response(503), OK)

    await call("list_user_phone_numbers")

    assert len(server.requests) == 2
    assert len(sleeps) == 1
    assert 0.375 <= sleeps[0] <= 0.5


async def test_exhausted_retries_raise_the_last_typed_error(call, server, sleeps):
    server.reply(httpx.Response(503, json={"detail": "busy"}))

    with pytest.raises(InternalServerError) as error:
        await call("list_user_phone_numbers")

    assert error.value.detail == "busy"
    assert len(server.requests) == 3
    assert 0.375 <= sleeps[0] <= 0.5
    assert 0.75 <= sleeps[1] <= 1.0


async def test_max_retries_zero_disables_retries(call, server, sleeps):
    server.reply(httpx.Response(503))

    with pytest.raises(InternalServerError):
        await call("list_user_phone_numbers", max_retries=0)

    assert len(server.requests) == 1
    assert sleeps == []


@pytest.mark.parametrize("status", [408, 429, 500, 502, 504])
async def test_get_is_retried_on_retryable_statuses(call, server, status):
    server.reply(httpx.Response(status), OK)

    await call("list_user_phone_numbers")

    assert len(server.requests) == 2


def in_ten_seconds():
    return format_datetime(datetime.now(timezone.utc) + timedelta(seconds=10), usegmt=True)


@pytest.mark.parametrize(
    ("retry_after", "low", "high"),
    [
        ("1.5", 1.5, 1.5),
        ("60", 60, 60),
        (in_ten_seconds, 8, 10),
        ("0", 0.375, 0.5),
        ("soon", 0.375, 0.5),
    ],
)
async def test_retry_after_is_honoured_up_to_sixty_seconds(
    call, server, sleeps, retry_after, low, high
):
    value = retry_after() if callable(retry_after) else retry_after
    server.reply(httpx.Response(429, headers={"Retry-After": value}), OK)

    await call("list_user_phone_numbers")

    assert low <= sleeps[0] <= high


async def test_long_retry_after_returns_original_error(call, server, sleeps):
    server.reply(httpx.Response(429, headers={"Retry-After": "120"}), OK)
    with pytest.raises(RateLimitError):
        await call("list_user_phone_numbers")
    assert len(server.requests) == 1
    assert sleeps == []


async def test_post_without_idempotency_key_is_not_retried_on_503(call, server):
    server.reply(httpx.Response(503), CANCELLED)

    with pytest.raises(InternalServerError):
        await call("cancel_request", "req_1")

    assert len(server.requests) == 1


async def test_post_without_idempotency_key_is_retried_on_429(call, server):
    server.reply(httpx.Response(429), CANCELLED)

    result = await call("cancel_request", "req_1")

    assert result.status == "cancelled"
    assert len(server.requests) == 2


@pytest.mark.parametrize(
    ("method", "args"),
    [("list_user_phone_numbers", ()), ("create_request", (CREATE_BODY,))],
)
async def test_conflict_is_never_retried(call, server, method, args):
    server.reply(httpx.Response(409, json={"detail": "already submitted"}), OK)

    with pytest.raises(ConflictError):
        await call(method, *args)

    assert len(server.requests) == 1


async def test_create_request_reuses_one_generated_idempotency_key_across_retries(call, server):
    server.reply(httpx.Response(503), httpx.Response(500), CREATED)

    await call("create_request", CREATE_BODY)

    keys = {request.headers["Idempotency-Key"] for request in server.requests}
    assert len(server.requests) == 3
    assert len(keys) == 1
    assert uuid.UUID(keys.pop()).version == 4


async def test_each_create_request_call_gets_its_own_key(call, server):
    server.reply(CREATED)

    await call("create_request", CREATE_BODY)
    await call("create_request", CREATE_BODY)

    first, second = (request.headers["Idempotency-Key"] for request in server.requests)
    assert first != second


async def test_caller_idempotency_key_wins_on_every_attempt(call, server):
    server.reply(httpx.Response(503), CREATED)

    await call("create_request", CREATE_BODY, "caller-key")

    assert [r.headers["Idempotency-Key"] for r in server.requests] == ["caller-key"] * 2


async def test_network_error_on_get_is_retried(call, server):
    server.reply(httpx.ConnectError("connection refused"), OK)

    await call("list_user_phone_numbers")

    assert len(server.requests) == 2


async def test_network_error_on_unsafe_post_raises_connection_error_without_retry(call, server):
    cause = httpx.ConnectError("connection refused")
    server.reply(cause, CANCELLED)

    with pytest.raises(APIConnectionError) as error:
        await call("cancel_request", "req_1")

    assert type(error.value) is APIConnectionError
    assert error.value.__cause__ is cause
    assert len(server.requests) == 1


async def test_timeout_raises_timeout_error_after_retries(call, server):
    cause = httpx.ReadTimeout("timed out")
    server.reply(cause)

    with pytest.raises(APITimeoutError) as error:
        await call("list_user_phone_numbers")

    assert isinstance(error.value, APIConnectionError)
    assert error.value.__cause__ is cause
    assert len(server.requests) == 3


async def test_rate_limit_error_after_exhausting_retries_on_post(call, server):
    server.reply(httpx.Response(429))

    with pytest.raises(RateLimitError):
        await call("cancel_request", "req_1")

    assert len(server.requests) == 3


async def test_task_cancellation_is_neither_retried_nor_turned_into_a_timeout(sleeps):
    started = asyncio.Event()
    calls = []

    async def hang(request):
        calls.append(request)
        started.set()
        await asyncio.Event().wait()

    async def fetch():
        async with AsyncAurora(api_key="key", transport=httpx.MockTransport(hang)) as client:
            await client.list_user_phone_numbers()

    task = asyncio.create_task(fetch())
    await started.wait()
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task
    assert len(calls) == 1
    assert sleeps == []
