import sys
from importlib.metadata import version

import httpx
import pytest

from aurorax_sdk import AsyncAurora, Aurora

PHONE_NUMBERS = httpx.Response(200, json={"phone_numbers": []})


async def test_every_request_carries_bearer_key_and_user_agent(call, server):
    server.reply(PHONE_NUMBERS)

    await call("list_user_phone_numbers", api_key="ask_secret")

    request = server.requests[0]
    python = "{}.{}.{}".format(*sys.version_info[:3])
    assert request.headers["Authorization"] == "Bearer ask_secret"
    assert request.headers["User-Agent"] == (
        f"aurorax-sdk-python/{version('aurorax-sdk')} python/{python}"
    )


async def test_defaults_to_production_and_applies_timeout_to_each_attempt(call, server):
    server.reply(PHONE_NUMBERS)

    await call("list_user_phone_numbers", timeout=2.5)

    request = server.requests[0]
    assert request.url.host == "sdk.aurorax.co"
    assert request.extensions["timeout"] == {"connect": 2.5, "read": 2.5, "write": 2.5, "pool": 2.5}


def test_api_key_falls_back_to_environment(monkeypatch, server):
    monkeypatch.setenv("AURORA_API_KEY", "ask_from_env")
    server.reply(PHONE_NUMBERS)

    with Aurora(transport=httpx.MockTransport(server)) as client:
        client.list_user_phone_numbers()

    assert server.requests[0].headers["Authorization"] == "Bearer ask_from_env"


@pytest.mark.parametrize("client_class", [Aurora, AsyncAurora])
@pytest.mark.parametrize(
    "options",
    [
        {},
        {"api_key": ""},
        {"api_key": "   "},
        {"api_key": "key", "base_url": "sdk.aurorax.co"},
        {"api_key": "key", "base_url": "ftp://sdk.aurorax.co"},
        {"api_key": "key", "base_url": "https://"},
        {"api_key": "key", "timeout": 0},
        {"api_key": "key", "max_retries": -1},
    ],
)
def test_invalid_configuration_raises_value_error(monkeypatch, client_class, options):
    monkeypatch.delenv("AURORA_API_KEY", raising=False)

    with pytest.raises(ValueError):
        client_class(**options)


@pytest.mark.parametrize("client_class", [Aurora, AsyncAurora])
def test_api_key_never_appears_in_client_representations(client_class):
    client = client_class(api_key="ask_super_secret")

    assert "ask_super_secret" not in repr(client)
    assert "ask_super_secret" not in str(client)
    assert "ask_super_secret" not in repr(vars(client))


@pytest.mark.parametrize("identifier", ["", "  ", ".", ".."])
async def test_invalid_identifiers_raise_before_any_http_call(call, server, identifier):
    with pytest.raises(ValueError):
        await call("get_call_transcript", "req_1", identifier)

    assert server.requests == []


async def test_blank_idempotency_key_is_rejected(call, server):
    with pytest.raises(ValueError):
        await call("create_request", {"objective": "x"}, " ")

    assert server.requests == []
