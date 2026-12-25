import json
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest

from aurorax_sdk import (
    AsyncAurora,
    Aurora,
    CallTranscriptResponse,
    CancelSdkRequestResponse,
    CreateSdkRequest,
    CreateSdkRequestResponse,
    CreateUserPhoneLinkResponse,
    ListRequestsResponse,
    ListUserPhoneNumbersResponse,
    PersonalisationOptionsInput,
    PhoneTarget,
    RequestDetail,
    SubmitRequestFormResponseResult,
    TargetOptionsInput,
    TriggerUserPhoneLinkResponse,
    UserDetailsInput,
    ValidateUserPhoneLinkResponse,
)

NOW = "2026-12-01T12:00:00Z"
REQUEST_ID = "req/1 2"
ENCODED_REQUEST_ID = "req%2F1%202"
PHONE = "+14155550188"
ENCODED_PHONE = "%2B14155550188"

CREATE_BODY = {
    "objective": "Ask whether the clinic is open on Saturday",
    "user_details": {"phone_number": PHONE, "full_name": "Sam Doe"},
    "targets": [{"phone_number": "+14155550100", "name": "Clinic"}],
}
CREATED = {"request_id": "req_1", "status": "processing", "created_at": NOW}
LIST_ITEM = {
    "request_id": "req_1",
    "end_user_id": "user",
    "status": "completed",
    "objective": "Check hours",
    "user_details": {},
    "created_at": NOW,
    "updated_at": NOW,
}
DETAIL = {
    **LIST_ITEM,
    "project_id": "project",
    "overall_summary": "Open on Saturday.",
    "results": [
        {
            "id": "res_1",
            "vendor_id": "vendor_1",
            "target_name": "Clinic",
            "created_at": NOW,
            "updated_at": NOW,
        }
    ],
    "calls": [{"id": "call_1", "status": "completed", "created_at": NOW}],
}
TRANSCRIPT = {
    "call_id": "call 1",
    "request_id": REQUEST_ID,
    "status": "completed",
    "items": [{"speaker": "agent", "content": "Hello", "start_time": 0.0}],
}
PHONE_NUMBER = {
    "id": "pn_1",
    "project_id": "project",
    "linked_phone_number_id": "lpn_1",
    "phone_number": PHONE,
    "status": "verification_pending",
    "created_at": NOW,
    "updated_at": NOW,
}
TRIGGER = {"id": "trg_1", "linked_phone_number_id": "lpn_1", "status": "attempted"}


@dataclass
class Case:
    args: tuple[Any, ...]
    method: str
    path: str
    reply: httpx.Response
    expected: Any
    query: dict[str, str] = field(default_factory=dict)
    body: Any = None
    headers: dict[str, str] = field(default_factory=dict)


CASES = {
    "create_request": Case(
        (CREATE_BODY, "key-1"),
        "POST",
        "/api/v1/requests",
        httpx.Response(202, json=CREATED),
        CreateSdkRequestResponse.model_validate(CREATED),
        body=CREATE_BODY,
        headers={"Idempotency-Key": "key-1"},
    ),
    "list_requests": Case(
        ("completed", 10, 20),
        "GET",
        "/api/v1/requests",
        httpx.Response(200, json={"requests": [LIST_ITEM], "total": 21, "limit": 10, "offset": 20}),
        ListRequestsResponse(requests=[LIST_ITEM], total=21, limit=10, offset=20),
        query={"status": "completed", "limit": "10", "offset": "20"},
    ),
    "cancel_request": Case(
        (REQUEST_ID, {"reason": "No longer needed"}),
        "POST",
        f"/api/v1/requests/{ENCODED_REQUEST_ID}/cancel",
        httpx.Response(
            200, json={"request_id": "req_1", "status": "cancelled", "cancelled_at": NOW}
        ),
        CancelSdkRequestResponse(request_id="req_1", status="cancelled", cancelled_at=NOW),
        body={"reason": "No longer needed"},
    ),
    "submit_request_response": Case(
        (REQUEST_ID, {"form_id": "form_1", "answers": {"day": "Friday"}}),
        "POST",
        f"/api/v1/requests/{ENCODED_REQUEST_ID}/responses",
        httpx.Response(202, json={"request_id": "req_1", "status": "in_progress"}),
        SubmitRequestFormResponseResult(request_id="req_1", status="in_progress"),
        body={"form_id": "form_1", "answers": {"day": "Friday"}},
    ),
    "get_request": Case(
        (REQUEST_ID,),
        "GET",
        f"/api/v1/requests/{ENCODED_REQUEST_ID}",
        httpx.Response(200, json=DETAIL),
        RequestDetail.model_validate(DETAIL),
    ),
    "get_call_transcript": Case(
        (REQUEST_ID, "call 1"),
        "GET",
        f"/api/v1/requests/{ENCODED_REQUEST_ID}/calls/call%201/transcript",
        httpx.Response(200, json=TRANSCRIPT),
        CallTranscriptResponse.model_validate(TRANSCRIPT),
    ),
    "get_call_recording": Case(
        (REQUEST_ID, "call 1", "bytes=0-3"),
        "GET",
        f"/api/v1/requests/{ENCODED_REQUEST_ID}/calls/call%201/recording",
        httpx.Response(206, content=b"ID3\x04", headers={"Content-Type": "audio/mpeg"}),
        b"ID3\x04",
        headers={"Range": "bytes=0-3"},
    ),
    "list_user_phone_numbers": Case(
        (),
        "GET",
        "/api/v1/user-phone-numbers",
        httpx.Response(200, json={"phone_numbers": [PHONE_NUMBER]}),
        ListUserPhoneNumbersResponse(phone_numbers=[PHONE_NUMBER]),
    ),
    "initiate_user_phone_link": Case(
        ({"phone_number": PHONE, "label": "Work"},),
        "POST",
        "/api/v1/user-phone-numbers",
        httpx.Response(201, json={"phone_number": PHONE_NUMBER, "trigger": TRIGGER}),
        CreateUserPhoneLinkResponse(phone_number=PHONE_NUMBER, trigger=TRIGGER),
        body={"phone_number": PHONE, "label": "Work"},
    ),
    "trigger_user_phone_link": Case(
        (PHONE,),
        "POST",
        f"/api/v1/user-phone-numbers/{ENCODED_PHONE}/triggers",
        httpx.Response(200, json={"phone_number": PHONE_NUMBER, "trigger": TRIGGER}),
        TriggerUserPhoneLinkResponse(phone_number=PHONE_NUMBER, trigger=TRIGGER),
    ),
    "validate_user_phone_link": Case(
        (PHONE, "trg_1", {"otp": "123456"}),
        "POST",
        f"/api/v1/user-phone-numbers/{ENCODED_PHONE}/triggers/trg_1/validate",
        httpx.Response(200, json={"phone_number": {**PHONE_NUMBER, "status": "available"}}),
        ValidateUserPhoneLinkResponse(phone_number={**PHONE_NUMBER, "status": "available"}),
        body={"otp": "123456"},
    ),
    "unlink_user_phone_number": Case(
        (PHONE,),
        "DELETE",
        f"/api/v1/user-phone-numbers/{ENCODED_PHONE}",
        httpx.Response(204),
        None,
    ),
}


@pytest.mark.parametrize("operation", CASES)
async def test_operation_sends_the_documented_request_and_parses_the_result(
    call, server, operation
):
    case = CASES[operation]
    server.reply(case.reply)

    result = await call(operation, *case.args)

    [request] = server.requests
    assert request.method == case.method
    assert request.url.raw_path.decode().partition("?")[0] == case.path
    assert dict(request.url.params) == case.query
    assert (json.loads(request.content) if request.content else None) == case.body
    for name, value in case.headers.items():
        assert request.headers[name] == value
    if operation != "create_request":
        assert "Idempotency-Key" not in request.headers
    assert result == case.expected
    assert type(result) is type(case.expected)


async def test_cancel_request_without_reason_sends_no_body(call, server):
    server.reply(CASES["cancel_request"].reply)

    await call("cancel_request", REQUEST_ID)

    assert server.requests[0].content == b""


async def test_typed_request_body_omits_fields_left_unset(call, server):
    server.reply(httpx.Response(202, json=CREATED))
    body = CreateSdkRequest(
        objective="Ask about Saturday hours",
        user_details=UserDetailsInput(phone_number=PHONE, full_name="Sam Doe"),
        targets=[PhoneTarget(phone_number="+14155550100", name="Clinic")],
    )

    await call("create_request", body)

    assert json.loads(server.requests[0].content) == {
        "objective": "Ask about Saturday hours",
        "user_details": {"phone_number": PHONE, "full_name": "Sam Doe"},
        "targets": [{"phone_number": "+14155550100", "name": "Clinic"}],
    }


async def test_typed_request_body_sends_deadline_metadata_and_discovery_controls(call, server):
    server.reply(httpx.Response(202, json=CREATED))
    body = CreateSdkRequest(
        objective="Ask about Saturday hours",
        user_details=UserDetailsInput(phone_number=PHONE, full_name="Sam Doe"),
        deadline="2030-06-01T17:00:00-07:00",
        target_options=TargetOptionsInput(
            initial_target_limit=10, allow_exceeding_target_limit=False
        ),
        personalisation_options=PersonalisationOptionsInput(languages=["hi", "en"]),
        metadata={"external_id": "job_4821"},
    )

    await call("create_request", body)

    assert json.loads(server.requests[0].content) == {
        "objective": "Ask about Saturday hours",
        "user_details": {"phone_number": PHONE, "full_name": "Sam Doe"},
        "deadline": "2030-06-01T17:00:00-07:00",
        "target_options": {"initial_target_limit": 10, "allow_exceeding_target_limit": False},
        "personalisation_options": {"languages": ["hi", "en"]},
        "metadata": {"external_id": "job_4821"},
    }


@pytest.mark.parametrize("limit", [0, 201])
def test_target_options_reject_out_of_range_initial_target_limit(limit):
    with pytest.raises(ValueError):
        TargetOptionsInput(initial_target_limit=limit)


def test_personalisation_options_allow_at_most_two_languages():
    with pytest.raises(ValueError):
        PersonalisationOptionsInput(languages=["hi", "en", "fr"])


async def test_typed_responses_expose_metadata_and_call_timing_fields(call, server):
    detail = {
        **DETAIL,
        "idempotency_key": "key-1",
        "metadata": {"external_id": "job_4821"},
        "calls": [
            {
                "id": "call_1",
                "status": "completed",
                "created_at": NOW,
                "disclosure_end_seconds": 12.5,
            }
        ],
    }
    server.reply(httpx.Response(200, json=detail))

    result = await call("get_request", REQUEST_ID)

    assert result.idempotency_key == "key-1"
    assert result.metadata == {"external_id": "job_4821"}
    assert result.calls[0].disclosure_end_seconds == 12.5


async def test_typed_responses_expose_list_metadata_and_transcript_timing(call, server):
    list_item = {
        **LIST_ITEM,
        "idempotency_key": "key-1",
        "metadata": {"external_id": "job_4821"},
    }
    transcript = {
        **TRANSCRIPT,
        "failure_reason": "Recipient hung up",
        "disclosure_end_seconds": 8.0,
    }
    server.reply(
        httpx.Response(200, json={"requests": [list_item], "total": 1, "limit": 20, "offset": 0}),
        httpx.Response(200, json=transcript),
    )

    page = await call("list_requests")
    call_transcript = await call("get_call_transcript", REQUEST_ID, "call 1")

    assert page.requests[0].idempotency_key == "key-1"
    assert page.requests[0].metadata == {"external_id": "job_4821"}
    assert call_transcript.failure_reason == "Recipient hung up"
    assert call_transcript.disclosure_end_seconds == 8.0


async def test_unknown_enum_values_and_extra_fields_still_parse(call, server):
    detail = {
        **DETAIL,
        "status": "paused_for_review",
        "priority": "high",
        "calls": [{"id": "call_1", "status": "transferring", "created_at": NOW}],
    }
    server.reply(httpx.Response(200, json=detail))

    result = await call("get_request", REQUEST_ID)

    assert result.status == "paused_for_review"
    assert result.model_extra == {"priority": "high"}
    assert result.calls[0].status == "transferring"


def test_requests_get_is_an_alias_for_get_request(server):
    server.reply(httpx.Response(200, json=DETAIL))

    with Aurora(api_key="key", transport=httpx.MockTransport(server)) as client:
        result = client.requests.get(REQUEST_ID)

    assert result.results[0].target_name == "Clinic"
    assert server.requests[0].url.raw_path.decode() == f"/api/v1/requests/{ENCODED_REQUEST_ID}"


async def test_async_requests_get_is_an_alias_for_get_request(server):
    server.reply(httpx.Response(200, json=DETAIL))

    async with AsyncAurora(api_key="key", transport=httpx.MockTransport(server)) as client:
        result = await client.requests.get(REQUEST_ID)

    assert result.created_at.tzinfo is not None
    assert server.requests[0].url.raw_path.decode() == f"/api/v1/requests/{ENCODED_REQUEST_ID}"
