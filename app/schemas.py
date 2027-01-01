from collections.abc import Iterator
from math import isfinite
from typing import Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    JsonValue,
    field_validator,
)

from app.err import NON_FINITE_PAYLOAD, UNSUPPORTED_PAYLOAD_TEXT


def _iter_scalars(value: JsonValue) -> Iterator[str | bool | int | float | None]:
    """Yield every scalar in a JSON value, including object keys."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _iter_scalars(item)
    elif isinstance(value, list):
        for item in value:
            yield from _iter_scalars(item)
    else:
        yield value


def _is_storable_text(value: str) -> bool:
    """Check for characters that PostgreSQL jsonb cannot store."""
    return "\x00" not in value and not any(
        "\ud800" <= character <= "\udfff" for character in value
    )


class EventCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: UUID
    event_type: str = Field(
        min_length=1,
        max_length=100,
        pattern=r"^[a-z][a-z0-9_]*$",
    )
    occurred_at: AwareDatetime
    payload: dict[str, JsonValue]

    @field_validator("payload")
    @classmethod
    def validate_payload(cls, payload: dict[str, JsonValue]) -> dict[str, JsonValue]:
        for value in _iter_scalars(payload):
            if isinstance(value, float) and not isfinite(value):
                raise ValueError(NON_FINITE_PAYLOAD)
            if isinstance(value, str) and not _is_storable_text(value):
                raise ValueError(UNSUPPORTED_PAYLOAD_TEXT)
        return payload


class EventSummary(BaseModel):
    event_id: UUID
    event_type: str
    occurred_at: AwareDatetime
    received_at: AwareDatetime
    delivery_status: Literal["pending", "delivered", "failed"] | None
    attempt_count: int | None
    next_attempt_at: AwareDatetime | None
    last_error: str | None
    last_http_status: int | None
    failed_at: AwareDatetime | None
    source_id: UUID | None


class EventDelivery(BaseModel):
    destination: str
    status: Literal["pending", "delivered", "failed"]
    attempt_count: int
    next_attempt_at: AwareDatetime | None
    last_error: str | None
    last_http_status: int | None
    failed_at: AwareDatetime | None


class EventDetail(EventSummary):
    payload: dict[str, JsonValue]
    deliveries: list[EventDelivery]


class EventDeliveryAttempt(BaseModel):
    destination: str
    replay_generation: int
    attempt_count: int
    started_at: AwareDatetime
    duration_ms: int
    is_successful: bool
    http_status: int | None
    error_type: str | None


class WebhookDestinationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(
        min_length=1,
        max_length=100,
        pattern=r"^[a-z][a-z0-9_-]*$",
    )
    url: HttpUrl


class WebhookDestinationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: HttpUrl | None = None
    is_active: bool | None = Field(default=None, strict=True)


class WebhookDestination(BaseModel):
    name: str
    url: str
    is_active: bool
    created_at: AwareDatetime


class EventSourceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(
        min_length=1,
        max_length=100,
        pattern=r"^[a-z][a-z0-9_-]*$",
    )


class EventSourceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: bool = Field(strict=True)


class EventSourceSummary(BaseModel):
    source_id: UUID
    name: str
    is_active: bool
    created_at: AwareDatetime


class EventSourceStats(BaseModel):
    source_id: UUID
    total_events: int
    delivered_events: int
    pending_events: int
    failed_events: int
    events_without_delivery: int


class EventSourceTraffic(BaseModel):
    minute: AwareDatetime
    event_count: int
    rejected_count: int


class EventSourceTimeline(BaseModel):
    minute: AwareDatetime
    event_count: int
    rejected_count: int
    analyzed_event_count: int | None
    is_anomaly: bool | None


class EventSourceAnalysis(BaseModel):
    minute: AwareDatetime
    event_count: int
    score: float
    threshold: float
    is_anomaly: bool
    model_hash: str
    created_at: AwareDatetime


class EventSourceAlert(BaseModel):
    alert_id: UUID
    source_id: UUID
    started_at: AwareDatetime
    last_anomaly_at: AwareDatetime
    resolved_at: AwareDatetime | None
    created_at: AwareDatetime


class EventSourceApiKey(BaseModel):
    source_id: UUID
    api_key: str
