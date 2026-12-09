import httpx

from aurorax_sdk import AsyncAurora, Aurora

NOW = "2026-12-01T12:00:00Z"


def item(number):
    return {
        "request_id": f"req_{number}",
        "end_user_id": "user",
        "status": "completed",
        "objective": "Check hours",
        "user_details": {},
        "created_at": NOW,
        "updated_at": NOW,
    }


def page(numbers, total, offset):
    requests = [item(number) for number in numbers]
    return httpx.Response(
        200, json={"requests": requests, "total": total, "limit": 2, "offset": offset}
    )


def sent_offsets(server):
    return [request.url.params["offset"] for request in server.requests]


def test_iter_requests_walks_every_page(server):
    server.reply(page([1, 2], 5, 0), page([3, 4], 5, 2), page([5], 5, 4))

    with Aurora(api_key="key", transport=httpx.MockTransport(server)) as client:
        ids = [request.request_id for request in client.iter_requests("completed", page_size=2)]

    assert ids == ["req_1", "req_2", "req_3", "req_4", "req_5"]
    assert sent_offsets(server) == ["0", "2", "4"]
    assert {request.url.params["limit"] for request in server.requests} == {"2"}
    assert {request.url.params["status"] for request in server.requests} == {"completed"}


def test_iter_requests_stops_on_an_empty_page(server):
    server.reply(page([1, 2], 10, 0), page([], 10, 2))

    with Aurora(api_key="key", transport=httpx.MockTransport(server)) as client:
        ids = [request.request_id for request in client.iter_requests(page_size=2)]

    assert ids == ["req_1", "req_2"]
    assert len(server.requests) == 2


async def test_async_iter_requests_walks_every_page(server):
    server.reply(page([1, 2], 3, 0), page([3], 3, 2))

    async with AsyncAurora(api_key="key", transport=httpx.MockTransport(server)) as client:
        ids = [request.request_id async for request in client.iter_requests(page_size=2)]

    assert ids == ["req_1", "req_2", "req_3"]
    assert sent_offsets(server) == ["0", "2"]
    assert "status" not in server.requests[0].url.params
