from math import isfinite
from typing import Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    field_validator,
)

from app.err import NON_FINITE_PAYLOAD


def _contains_non_finite_number(value: JsonValue) -> bool:
    if isinstance(value, float):
        return not isfinite(value)
    if isinstance(value, list):
        return any(_contains_non_finite_number(item) for item in value)
    if isinstance(value, dict):
        return any(_contains_non_finite_number(item) for item in value.values())
    return False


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
        if _contains_non_finite_number(payload):
            raise ValueError(NON_FINITE_PAYLOAD)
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


class EventDetail(EventSummary):
    payload: dict[str, JsonValue]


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


class EventSourceTimeline(BaseModel):
    minute: AwareDatetime
    event_count: int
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
