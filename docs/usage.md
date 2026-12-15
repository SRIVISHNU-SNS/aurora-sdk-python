# Using the Aurora Python SDK

## Create a request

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

## Methods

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

Use `iter_requests` to read across pages. For async code, use `async with AsyncAurora() as client`, await individual calls, and use `async for` with `iter_requests`. Recordings are returned as `bytes`; pass `byte_range` to download part of a recording.

## Configuration and retries

`Aurora` and `AsyncAurora` read `AURORA_API_KEY`. Override it with `api_key`. For staging, set `base_url="https://staging.sdk.aurorax.co"` and use a staging key. The default `timeout` is 30 seconds per HTTP phase. Set `max_retries=0` to disable retries.

The client retries GET, DELETE, and request creation up to twice on connection failures, timeouts, HTTP 408, 429, or 5xx. Other POST operations retry only on 429. A `Retry-After` longer than 60 seconds returns the API error immediately.

Request creation reuses one idempotency key across automatic retries. To retry the same operation after a process restart, supply a stable `idempotency_key`.

## Errors

Catch `AuroraAPIError` for unsuccessful HTTP responses. Inspect `status_code` and `detail`; include `correlation_id` when contacting support. Catch `APIConnectionError` for transport failures, including `APITimeoutError`.

## Development

```bash
uv sync --group dev
uv run ruff check
uv run ruff format --check
uv run mypy
uv run pytest
uv build
uv run python -W error::UserWarning -m pdoc aurorax_sdk -d google -o site
```
