"""The HTTP shape of each Aurora operation, shared by the sync and async clients."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar
from urllib.parse import quote

import httpx
import pydantic

from .errors import AuroraError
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
    SubmitRequestFormResponseRequest,
    SubmitRequestFormResponseResult,
    TriggerUserPhoneLinkResponse,
    ValidateUserPhoneLinkRequest,
    ValidateUserPhoneLinkResponse,
)

ResultT = TypeVar("ResultT")
ModelT = TypeVar("ModelT", bound=pydantic.BaseModel)


@dataclass(frozen=True)
class Operation(Generic[ResultT]):
    method: str
    path: str
    parse: Callable[[httpx.Response], ResultT]
    params: Mapping[str, str | int] | None = None
    json: Any = None
    headers: Mapping[str, str] = field(default_factory=dict)

    @property
    def retry_safe(self) -> bool:
        return self.method in {"GET", "DELETE"} or "Idempotency-Key" in self.headers


def create_request(
    body: CreateSdkRequest | Mapping[str, Any], idempotency_key: str | None
) -> Operation[CreateSdkRequestResponse]:
    if idempotency_key is None:
        idempotency_key = str(uuid.uuid4())
    elif not idempotency_key.strip():
        raise ValueError("idempotency_key must not be blank.")
    return Operation(
        "POST",
        "api/v1/requests",
        _model(CreateSdkRequestResponse),
        json=_json(body),
        headers={"Idempotency-Key": idempotency_key},
    )


def list_requests(
    status: str | None, limit: int | None, offset: int | None
) -> Operation[ListRequestsResponse]:
    query = {"status": status, "limit": limit, "offset": offset}
    return Operation(
        "GET",
        "api/v1/requests",
        _model(ListRequestsResponse),
        params={name: value for name, value in query.items() if value is not None},
    )


def cancel_request(
    request_id: str, body: CancelSdkRequestInput | Mapping[str, Any] | None
) -> Operation[CancelSdkRequestResponse]:
    return Operation(
        "POST",
        f"api/v1/requests/{_segment(request_id)}/cancel",
        _model(CancelSdkRequestResponse),
        json=None if body is None else _json(body),
    )


def submit_request_response(
    request_id: str, body: SubmitRequestFormResponseRequest | Mapping[str, Any]
) -> Operation[SubmitRequestFormResponseResult]:
    return Operation(
        "POST",
        f"api/v1/requests/{_segment(request_id)}/responses",
        _model(SubmitRequestFormResponseResult),
        json=_json(body),
    )


def get_request(request_id: str) -> Operation[RequestDetail]:
    return Operation("GET", f"api/v1/requests/{_segment(request_id)}", _model(RequestDetail))


def get_call_transcript(request_id: str, call_id: str) -> Operation[CallTranscriptResponse]:
    return Operation(
        "GET",
        f"api/v1/requests/{_segment(request_id)}/calls/{_segment(call_id)}/transcript",
        _model(CallTranscriptResponse),
    )


def get_call_recording(request_id: str, call_id: str, byte_range: str | None) -> Operation[bytes]:
    return Operation(
        "GET",
        f"api/v1/requests/{_segment(request_id)}/calls/{_segment(call_id)}/recording",
        _content,
        headers={} if byte_range is None else {"Range": byte_range},
    )


def list_user_phone_numbers() -> Operation[ListUserPhoneNumbersResponse]:
    return Operation("GET", "api/v1/user-phone-numbers", _model(ListUserPhoneNumbersResponse))


def initiate_user_phone_link(
    body: InitiateUserPhoneLinkRequest | Mapping[str, Any],
) -> Operation[CreateUserPhoneLinkResponse]:
    return Operation(
        "POST", "api/v1/user-phone-numbers", _model(CreateUserPhoneLinkResponse), json=_json(body)
    )


def trigger_user_phone_link(phone_number: str) -> Operation[TriggerUserPhoneLinkResponse]:
    return Operation(
        "POST",
        f"api/v1/user-phone-numbers/{_segment(phone_number)}/triggers",
        _model(TriggerUserPhoneLinkResponse),
    )


def validate_user_phone_link(
    phone_number: str, trigger_id: str, body: ValidateUserPhoneLinkRequest | Mapping[str, Any]
) -> Operation[ValidateUserPhoneLinkResponse]:
    return Operation(
        "POST",
        f"api/v1/user-phone-numbers/{_segment(phone_number)}/triggers/{_segment(trigger_id)}/validate",
        _model(ValidateUserPhoneLinkResponse),
        json=_json(body),
    )


def unlink_user_phone_number(phone_number: str) -> Operation[None]:
    return Operation("DELETE", f"api/v1/user-phone-numbers/{_segment(phone_number)}", _nothing)


def _segment(value: str) -> str:
    if not value.strip() or value in {".", ".."}:
        raise ValueError("An identifier is required.")
    return quote(value, safe="")


def _json(body: pydantic.BaseModel | Mapping[str, Any]) -> Any:
    if isinstance(body, pydantic.BaseModel):
        return body.model_dump(mode="json", exclude_unset=True)
    return dict(body)


def _model(model: type[ModelT]) -> Callable[[httpx.Response], ModelT]:
    def parse(response: httpx.Response) -> ModelT:
        try:
            return model.model_validate_json(response.content)
        except pydantic.ValidationError as exc:
            correlation_id = response.headers.get("x-correlation-id")
            suffix = f" (correlation id {correlation_id})" if correlation_id else ""
            raise AuroraError(
                f"Aurora returned a response that does not match {model.__name__}{suffix}"
            ) from exc

    return parse


def _content(response: httpx.Response) -> bytes:
    return response.content


def _nothing(response: httpx.Response) -> None:
    return None
