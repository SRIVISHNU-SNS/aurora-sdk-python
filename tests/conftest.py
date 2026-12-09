import httpx
import pytest

import aurorax_sdk.async_client as async_module
import aurorax_sdk.client as sync_module
from aurorax_sdk import AsyncAurora, Aurora

API_KEY = "ask_test_key"


class Server:
    """Replays queued outcomes in order, repeating the last one, and records every request."""

    def __init__(self):
        self.outcomes = []
        self.requests = []

    def reply(self, *outcomes):
        self.outcomes.extend(outcomes)
        return self

    def __call__(self, request):
        self.requests.append(request)
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return httpx.Response(outcome.status_code, headers=outcome.headers, content=outcome.content)


@pytest.fixture
def server():
    return Server()


@pytest.fixture(autouse=True)
def sleeps(monkeypatch):
    delays = []

    async def record(delay):
        delays.append(delay)

    monkeypatch.setattr(sync_module, "_sleep", delays.append)
    monkeypatch.setattr(async_module, "_sleep", record)
    return delays


@pytest.fixture(params=["sync", "async"])
def call(request, server):
    """Run one client method on a fresh sync or async client wired to ``server``."""

    async def call(method, *args, **options):
        options = {"api_key": API_KEY, **options}
        if request.param == "sync":
            with Aurora(transport=httpx.MockTransport(server), **options) as aurora:
                return getattr(aurora, method)(*args)
        async with AsyncAurora(transport=httpx.MockTransport(server), **options) as aurora:
            return await getattr(aurora, method)(*args)

    return call
