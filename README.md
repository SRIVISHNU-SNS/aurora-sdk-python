# Aurora Python SDK

Synchronous and asynchronous Python clients for the Aurora REST API. Use them to create requests, follow their status, read results and call transcripts, download call recordings, and link user phone numbers. Requires Python 3.10 or newer.

[Public API reference](https://sdk.aurorax.co/docs/api-reference/introduction)

## Installation

Install from this checkout:

```bash
uv pip install .
```

## Get started

Supply a project API key through the `AURORA_API_KEY` environment variable. Use a request ID that belongs to that project.

```python
from aurorax_sdk import Aurora

with Aurora() as client:
    request = client.requests.get("req_example")
    print(request.status, request.overall_summary)
    for result in request.results:
        print(result.target_name, result.summary)
```

`client.requests.get(request_id)` and `client.get_request(request_id)` do the same thing.

## Configuration

Pass these keyword arguments to `Aurora` or `AsyncAurora`:

| Option | Default | Meaning |
| --- | --- | --- |
| `api_key` | `AURORA_API_KEY` environment variable | Project API key. A missing or blank key raises `ValueError`. |
| `base_url` | `https://sdk.aurorax.co` | API endpoint. For staging, use `https://staging.sdk.aurorax.co` with a staging project key. |
| `timeout` | `30.0` | Timeout in seconds for each attempt. It applies separately to the connect, read, write, and connection-pool phases (httpx semantics). Each retry gets a new timeout. |
| `max_retries` | `2` | Retries after the first attempt (up to 3 attempts). `0` disables retries. |
| `transport` | `None` | Custom `httpx.BaseTransport` (sync) or `httpx.AsyncBaseTransport` (async), for example for tests. |

The client never shows the API key in its `repr`. Every request sends `Authorization: Bearer <key>` and `User-Agent: aurorax-sdk-python/<sdk version> python/<python version>`. The client does not follow redirects.

When you do not use a context manager, call `client.close()` (sync) or `await client.aclose()` (async) when you finish.

## Operations

Each method returns a typed Pydantic model from `aurorax_sdk.models`. Response models keep fields that this SDK does not know in `model_extra`. Status and category fields are plain strings, so new values from the API do not cause errors. Request bodies accept the typed request model (for example `CreateSdkRequest`) or a plain `dict` with the field names from the public API reference.

| Method | HTTP call | Returns |
| --- | --- | --- |
| `create_request(body, idempotency_key=None)` | `POST /api/v1/requests` | `CreateSdkRequestResponse` |
| `list_requests(status=None, limit=None, offset=None)` | `GET /api/v1/requests` | `ListRequestsResponse` |
| `iter_requests(status=None, page_size=50)` | `GET /api/v1/requests`, all pages | iterator of `RequestListItem` |
| `cancel_request(request_id, body=None)` | `POST /api/v1/requests/{request_id}/cancel` | `CancelSdkRequestResponse` |
| `submit_request_response(request_id, body)` | `POST /api/v1/requests/{request_id}/responses` | `SubmitRequestFormResponseResult` |
| `get_request(request_id)` | `GET /api/v1/requests/{request_id}` | `RequestDetail` |
| `get_call_transcript(request_id, call_id)` | `GET .../calls/{call_id}/transcript` | `CallTranscriptResponse` |
| `get_call_recording(request_id, call_id, byte_range=None)` | `GET .../calls/{call_id}/recording` | `bytes` |
| `list_user_phone_numbers()` | `GET /api/v1/user-phone-numbers` | `ListUserPhoneNumbersResponse` |
| `initiate_user_phone_link(body)` | `POST /api/v1/user-phone-numbers` | `CreateUserPhoneLinkResponse` |
| `trigger_user_phone_link(phone_number)` | `POST .../{phone_number}/triggers` | `TriggerUserPhoneLinkResponse` |
| `validate_user_phone_link(phone_number, trigger_id, body)` | `POST .../{phone_number}/triggers/{trigger_id}/validate` | `ValidateUserPhoneLinkResponse` |
| `unlink_user_phone_number(phone_number)` | `DELETE /api/v1/user-phone-numbers/{phone_number}` | `None` |

The client percent-encodes each identifier as one path segment. A blank identifier, `.` or `..` raises `ValueError` before any HTTP call. `byte_range` sets the `Range` header, for example `"bytes=0-1048575"`.

```python
from aurorax_sdk import Aurora, CreateSdkRequest, PhoneTarget, UserDetailsInput

with Aurora() as client:
    created = client.create_request(
        CreateSdkRequest(
            objective="Ask whether the clinic is open on Saturday morning",
            user_details=UserDetailsInput(phone_number="+14155550188", full_name="Sam Doe"),
            targets=[PhoneTarget(phone_number="+14155550100", name="Sunrise Clinic")],
        )
    )
    print(created.request_id, created.status)
```

## Retries and idempotency

The client retries these failures with backoff:

- connection errors and timeouts,
- HTTP 408, HTTP 429, and every HTTP 5xx status.

Only retry-safe calls are retried after these failures: GET and DELETE calls, and POST calls that send an `Idempotency-Key` header. Other POST calls (cancel, submit, and the phone-link calls) are retried only on HTTP 429, because then the server did not process the request. HTTP 409 and other 4xx statuses are never retried.

Before retry `n` (0 for the first retry), the client waits for the `Retry-After` header value if it is more than 0 and at most 60 seconds. Both delta-seconds and HTTP-date values are accepted. A longer delay returns the original API error immediately. Without a usable delay, the client waits `min(0.5 * 2**n, 8)` seconds multiplied by a random factor from 0.75 to 1.0. When the retries are exhausted, the client raises the error of the last attempt.

`create_request` always sends an `Idempotency-Key` header. If you do not pass `idempotency_key`, the client makes a random UUID once per call and sends the same key on every retry, so a retry cannot create a second request. To make your own retries safe across process restarts, pass a stable key of your own.

On `AsyncAurora`, cancelling the calling task stops the call at once. The client does not retry it and does not convert it into a timeout error.

## Errors

All exceptions that the SDK raises are subclasses of `AuroraError`. Import them from `aurorax_sdk`.

- `AuroraError`: base class.
  - `APIConnectionError`: no HTTP response arrived. The original `httpx` exception is the `__cause__`.
    - `APITimeoutError`: an attempt exceeded `timeout`.
  - `AuroraAPIError`: Aurora returned a non-2xx status, including a 3xx redirect.
    - `BadRequestError` (400)
    - `AuthenticationError` (401)
    - `PaymentRequiredError` (402)
    - `PermissionDeniedError` (403)
    - `NotFoundError` (404)
    - `ConflictError` (409)
    - `UnprocessableEntityError` (422)
    - `RateLimitError` (429)
    - `InternalServerError` (500 and higher)

Other statuses raise `AuroraAPIError` itself. `AuroraAPIError` has these attributes:

- `status_code`: the HTTP status.
- `detail`: the `detail` member of a JSON body, else the whole JSON body, else the raw text.
- `correlation_id`: the `x-correlation-id` response header, or `None`. Give this value to Aurora support.
- `headers`: the response headers.

A successful response that does not match the expected model raises `AuroraError`. Invalid arguments, such as a missing API key or a bad `base_url`, raise `ValueError`.

```python
from aurorax_sdk import Aurora, NotFoundError, RateLimitError

with Aurora() as client:
    try:
        client.get_request("req_missing")
    except NotFoundError as error:
        print(error.detail, error.correlation_id)
    except RateLimitError:
        print("Slow down and try again later.")
```

## Pagination

`list_requests` returns one page with `requests`, `total`, `limit`, and `offset`. `iter_requests` fetches pages of `page_size` items (at most 100) and yields every `RequestListItem`. It stops at an empty page or when it has read `total` items.

```python
with Aurora() as client:
    for request in client.iter_requests(status="completed"):
        print(request.request_id, request.overall_summary)
```

## Async usage

`AsyncAurora` has the same methods as `Aurora`. Each method is a coroutine, and `iter_requests` is an async iterator.

```python
import asyncio

from aurorax_sdk import AsyncAurora


async def main() -> None:
    async with AsyncAurora() as client:
        request = await client.requests.get("req_example")
        print(request.status)
        async for item in client.iter_requests(page_size=100):
            print(item.request_id)


asyncio.run(main())
```

## Development

Run these commands from the repository root. The tests use a mock HTTP transport, so they need no network access and no credentials.

```bash
uv sync --group dev
uv run ruff check
uv run ruff format --check
uv run mypy
uv run pytest
uv build
uv run python -W error::UserWarning -m pdoc aurorax_sdk -d google -o site
```

CI (`.github/workflows/ci.yml`) runs the same checks on Python 3.10, 3.11, 3.12, and 3.13.

## Documentation

The API reference is generated from the docstrings with [pdoc](https://pdoc.dev). The docstrings use the Google style, so always pass `-d google`.

```bash
uv run pdoc aurorax_sdk -d google            # live preview in the browser
uv run pdoc aurorax_sdk -d google -o site    # static HTML in site/
```

Open `site/index.html` after a static build. The CI build treats pdoc warnings, such as an annotation it cannot resolve, as errors.
