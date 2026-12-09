import httpx
import pytest

from aurorax_sdk import (
    AuroraAPIError,
    AuroraError,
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


@pytest.mark.parametrize(
    ("status", "error_class"),
    [
        (400, BadRequestError),
        (401, AuthenticationError),
        (402, PaymentRequiredError),
        (403, PermissionDeniedError),
        (404, NotFoundError),
        (409, ConflictError),
        (422, UnprocessableEntityError),
        (429, RateLimitError),
        (500, InternalServerError),
        (503, InternalServerError),
        (418, AuroraAPIError),
        (302, AuroraAPIError),
    ],
)
async def test_status_maps_to_error_class(call, server, status, error_class):
    server.reply(httpx.Response(status, headers={"Location": "https://example.com/"}))

    with pytest.raises(AuroraAPIError) as error:
        await call("get_request", "req_1", max_retries=0)

    assert type(error.value) is error_class
    assert isinstance(error.value, AuroraError)
    assert error.value.status_code == status
    assert len(server.requests) == 1


@pytest.mark.parametrize(
    ("response", "detail"),
    [
        (httpx.Response(404, json={"detail": "Request not found"}), "Request not found"),
        (httpx.Response(409, json={"detail": {"code": "terminal"}}), {"code": "terminal"}),
        (
            httpx.Response(422, json={"detail": [{"loc": ["body"], "msg": "bad", "type": "x"}]}),
            [{"loc": ["body"], "msg": "bad", "type": "x"}],
        ),
        (httpx.Response(400, json={"error": "bad"}), {"error": "bad"}),
        (httpx.Response(502, text="Bad gateway"), "Bad gateway"),
    ],
)
async def test_error_detail_is_extracted_from_the_body(call, server, response, detail):
    server.reply(response)

    with pytest.raises(AuroraAPIError) as error:
        await call("get_request", "req_1", max_retries=0)

    assert error.value.detail == detail


async def test_error_carries_correlation_id_and_headers(call, server):
    server.reply(
        httpx.Response(
            404,
            json={"detail": "Request not found"},
            headers={"x-correlation-id": "corr-123", "x-extra": "1"},
        )
    )

    with pytest.raises(NotFoundError) as error:
        await call("get_request", "req_1")

    assert error.value.correlation_id == "corr-123"
    assert error.value.headers["x-extra"] == "1"
    assert (
        str(error.value) == "Aurora returned HTTP 404: Request not found (correlation id corr-123)"
    )


async def test_message_omits_correlation_id_when_absent(call, server):
    server.reply(httpx.Response(401, json={"detail": "Invalid API key"}))

    with pytest.raises(AuthenticationError) as error:
        await call("get_request", "req_1")

    assert error.value.correlation_id is None
    assert str(error.value) == "Aurora returned HTTP 401: Invalid API key"


async def test_unexpected_success_body_raises_aurora_error(call, server):
    server.reply(httpx.Response(200, json={"unexpected": True}))

    with pytest.raises(AuroraError) as error:
        await call("get_request", "req_1")

    assert not isinstance(error.value, AuroraAPIError)
