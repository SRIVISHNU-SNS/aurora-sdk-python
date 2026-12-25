"""Pydantic models for Aurora request bodies and responses.

Response models keep unknown fields (``model_extra``), and enum-valued fields are plain
strings so that values added to the API later still parse. Request models reject unknown
fields to catch typos; send a plain mapping instead to use a field this SDK does not know.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _ResponseModel(BaseModel):
    model_config = ConfigDict(extra="allow")


class CoordinatesInput(_RequestModel):
    """Latitude and longitude of a search centre."""

    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class SearchLocationInput(_RequestModel):
    """Where to discover businesses: an address, coordinates, or both."""

    address: str | None = Field(default=None, max_length=500)
    coordinates: CoordinatesInput | None = None


class TargetOptionsInput(_RequestModel):
    """Controls automatic business discovery; ``radius`` is in metres."""

    auto_discover_relevant_businesses: bool = True
    search_location: SearchLocationInput | None = None
    radius: int | None = Field(default=None, ge=100, le=500_000)
    country_blacklist: list[str] = Field(default_factory=list, max_length=250)
    initial_target_limit: int = Field(default=200, ge=1, le=200)
    allow_exceeding_target_limit: bool = True


class VoicePreferenceInput(_RequestModel):
    """Preferred agent voice; ``gender`` is ``auto``, ``male`` or ``female``."""

    gender: str = "auto"


class PersonalisationOptionsInput(_RequestModel):
    """Caller ID (E.164) and voice preference for outbound calls."""

    caller_id: str | None = None
    voice_preference: VoicePreferenceInput | None = None
    languages: list[str] | None = Field(default=None, max_length=2)


class UserDetailsInput(_RequestModel):
    """The end user Aurora acts for; ``phone_number`` is E.164."""

    phone_number: str
    full_name: str = Field(min_length=1, max_length=255)
    timezone: str | None = Field(default=None, max_length=64)


class PhoneTarget(_RequestModel):
    """A target to call directly by phone number."""

    phone_number: str
    name: str = Field(min_length=1, max_length=255)
    is_business: bool = True


class NamedBusinessTarget(_RequestModel):
    """A business target identified by name and address."""

    business: str = Field(min_length=1, max_length=255)
    address: str = Field(min_length=1, max_length=500)


class GmapsLinkTarget(_RequestModel):
    """A business target identified by its Google Maps link."""

    business_gmaps_link: str = Field(min_length=10, max_length=2000)


class CreateSdkRequest(_RequestModel):
    """Body of ``create_request``; optional fields left unset are not sent."""

    objective: str = Field(min_length=1, max_length=4000)
    user_details: UserDetailsInput
    deadline: datetime | None = None
    targets: list[PhoneTarget | NamedBusinessTarget | GmapsLinkTarget] = Field(default_factory=list)
    target_options: TargetOptionsInput = Field(default_factory=TargetOptionsInput)
    personalisation_options: PersonalisationOptionsInput | None = None
    webhook_uri: str | None = None
    metadata: dict[str, Any] | None = None
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)


class CancelSdkRequestInput(_RequestModel):
    """Optional body of ``cancel_request``."""

    reason: str | None = Field(default=None, max_length=500)


class SubmitRequestFormResponseRequest(_RequestModel):
    """Answers to the request's pending form."""

    form_id: str | None = Field(default=None, min_length=1, max_length=128)
    answers: dict[str, Any] = Field(default_factory=dict)


class InitiateUserPhoneLinkRequest(_RequestModel):
    """Body of ``initiate_user_phone_link``; ``phone_number`` is E.164."""

    phone_number: str
    label: str | None = Field(default=None, max_length=128)


class ValidateUserPhoneLinkRequest(_RequestModel):
    """The one-time code the user received."""

    otp: str = Field(min_length=1, max_length=32)


class CreateSdkRequestResponse(_ResponseModel):
    """Acknowledgement of a newly created request."""

    request_id: str
    status: str
    created_at: datetime


class RequestListItem(_ResponseModel):
    """One request in a ``list_requests`` page.

    ``status`` is ``processing``, ``needs_input``, ``in_progress``, ``completed``, ``failed``
    or ``cancelled``; later API versions may add values.
    """

    request_id: str
    api_key_id: str | None = None
    end_user_id: str
    status: str
    objective: str
    user_details: dict[str, Any]
    targets: list[dict[str, Any]] = Field(default_factory=list)
    target_options: dict[str, Any] = Field(default_factory=dict)
    overall_summary: str | None = None
    idempotency_key: str | None = None
    metadata: dict[str, Any] | None = None
    call_count: int = 0
    result_count: int = 0
    created_at: datetime
    submitted_at: datetime | None = None
    completed_at: datetime | None = None
    updated_at: datetime


class ListRequestsResponse(_ResponseModel):
    """One page of requests and the total count across all pages."""

    requests: list[RequestListItem]
    total: int
    limit: int
    offset: int


class CancelSdkRequestResponse(_ResponseModel):
    """Outcome of ``cancel_request``."""

    request_id: str
    status: str
    cancelled_at: datetime


class SubmitRequestFormResponseResult(_ResponseModel):
    """Outcome of ``submit_request_response``."""

    request_id: str
    status: str


class RequestResultItem(_ResponseModel):
    """A ranked result Aurora found for a request."""

    id: str
    vendor_id: str
    target_name: str
    phone_number: str | None = None
    address: str | None = None
    gmaps_url: str | None = None
    summary: str | None = None
    match_percentage: int | None = None
    details: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


class RequestCallSummary(_ResponseModel):
    """One call placed for a request.

    ``status`` is ``queued``, ``scheduled``, ``ringing``, ``connected``, ``completed`` or
    ``failed``. ``completion_category`` is ``talked_to_human``, ``voice_mail``, ``ivr``,
    ``declined`` or ``did_not_connect`` once the call ends. Later API versions may add values.
    """

    id: str
    vendor_id: str | None = None
    target_name: str | None = None
    target_phone: str | None = None
    status: str
    completion_category: str | None = None
    failure_reason: str | None = None
    summary: str | None = None
    scheduled_at: datetime | None = None
    completed_at: datetime | None = None
    duration_seconds: float | None = None
    disclosure_end_seconds: float | None = None
    has_recording: bool = False
    has_transcript: bool = False
    created_at: datetime


class RequestDetail(_ResponseModel):
    """A request with its status, pending form, results, and calls."""

    request_id: str
    project_id: str
    api_key_id: str | None = None
    end_user_id: str
    status: str
    objective: str
    user_details: dict[str, Any]
    targets: list[dict[str, Any]] = Field(default_factory=list)
    target_options: dict[str, Any] = Field(default_factory=dict)
    personalisation_options: dict[str, Any] | None = None
    personalisation_applied: dict[str, Any] | None = None
    pending_form: dict[str, Any] | None = None
    clarifications: list[dict[str, Any]] = Field(default_factory=list)
    overall_summary: str | None = None
    final_output: dict[str, Any] | None = None
    results: list[RequestResultItem] = Field(default_factory=list)
    calls: list[RequestCallSummary] = Field(default_factory=list)
    webhook_uri: str | None = None
    idempotency_key: str | None = None
    metadata: dict[str, Any] | None = None
    created_at: datetime
    submitted_at: datetime | None = None
    completed_at: datetime | None = None
    updated_at: datetime


RequestDetailResponse = RequestDetail


class CallTranscriptItem(_ResponseModel):
    """One utterance; times are seconds from the start of the call."""

    speaker: str
    content: str
    start_time: float | None = None
    end_time: float | None = None


class CallTranscriptResponse(_ResponseModel):
    """A call's transcript, status, and summary."""

    call_id: str
    request_id: str
    status: str
    completion_category: str | None = None
    failure_reason: str | None = None
    summary: str | None = None
    disclosure_end_seconds: float | None = None
    items: list[CallTranscriptItem] = Field(default_factory=list)


class UserPhoneNumber(_ResponseModel):
    """A user phone number linked as a caller ID.

    ``status`` is ``verification_pending``, ``available`` or ``unlinked``; later API
    versions may add values.
    """

    id: str
    project_id: str
    linked_phone_number_id: str
    phone_number: str
    label: str | None = None
    status: str
    linking_service: str | None = None
    verification_service: str | None = None
    number_of_otp_send_attempts_remaining: int | None = None
    otp_trigger_cooldown_timestamp: int | None = None
    linked_at: datetime | None = None
    unlinked_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class LinkTrigger(_ResponseModel):
    """One OTP send attempt; ``status`` is ``attempted`` or ``validated``."""

    id: str
    linked_phone_number_id: str
    status: str


class ListUserPhoneNumbersResponse(_ResponseModel):
    """Every user phone number in the project."""

    phone_numbers: list[UserPhoneNumber]


class CreateUserPhoneLinkResponse(_ResponseModel):
    """The new phone number and the OTP sent to it."""

    phone_number: UserPhoneNumber
    trigger: LinkTrigger


class TriggerUserPhoneLinkResponse(_ResponseModel):
    """The phone number and the newly sent OTP."""

    phone_number: UserPhoneNumber
    trigger: LinkTrigger


class ValidateUserPhoneLinkResponse(_ResponseModel):
    """The phone number after a successful OTP check."""

    phone_number: UserPhoneNumber
