from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sqlalchemy import text

if TYPE_CHECKING:
    from datetime import datetime
    from typing import Any

    from sqlalchemy.ext.asyncio import AsyncConnection

type Json = str | bool | int | float | dict[str, Json] | list[Json] | None


@dataclass
class DbOutput[T]:
    inner: Generator[T]

    def first(self) -> T | None:
        """Get the first result if available."""
        try:
            return self.inner.__next__()
        except BaseException:
            return None

    def all(self) -> Generator[T]:
        return self.inner


@dataclass
class ClaimAlertNotificationOutput:
    notification_id: Any | None
    alert_id: Any | None
    notification_type: str | None
    status: str | None
    attempt_count: int | None
    created_at: datetime | None
    source_id: Any | None
    started_at: datetime | None
    resolved_at: datetime | None


async def claim_alert_notification(
    conn: AsyncConnection, *, max_attempts: int | None
) -> DbOutput[ClaimAlertNotificationOutput]:
    result = await conn.execute(
        text("""with candidate as (
    select
        notification_id,
        alert_id,
        attempt_count >= :max_attempts as exhausted
    from alert_notifications as due
    where status = 'pending'
        and next_attempt_at <= current_timestamp
        and not (
            notification_type = 'resolved'
            and exists (
                select 1
                from alert_notifications as opened
                where opened.alert_id = due.alert_id
                    and opened.notification_type = 'opened'
                    and opened.status = 'pending'
            )
        )
    order by
        next_attempt_at,
        notification_id
    limit 1
    for update skip locked
)
update alert_notifications as notification
set
    status = case
        when candidate.exhausted then 'failed'
        else 'pending'
    end,
    attempt_count = notification.attempt_count + case
        when candidate.exhausted then 0
        else 1
    end,
    next_attempt_at = case
        when candidate.exhausted then null
        else current_timestamp + interval '30 seconds'
    end,
    failed_at = case
        when candidate.exhausted then current_timestamp
        else null
    end,
    last_error = case
        when candidate.exhausted then 'AttemptsExhausted'
        else notification.last_error
    end,
    last_http_status = case
        when candidate.exhausted then null
        else notification.last_http_status
    end
from candidate
join event_source_alerts as alert using (alert_id)
where notification.notification_id = candidate.notification_id
returning
    notification.notification_id,
    notification.alert_id,
    notification.notification_type,
    notification.status,
    notification.attempt_count,
    notification.created_at,
    alert.source_id,
    alert.started_at,
    alert.resolved_at;
"""),
        {"max_attempts": max_attempts},
    )
    return DbOutput(ClaimAlertNotificationOutput(*row) for row in result)  # type: ignore


@dataclass
class ClaimWebhookDeliveryOutput:
    status: str | None
    event_id: Any | None
    destination: str | None
    url: str | None
    attempt_count: int | None
    replay_generation: int | None
    event_type: str | None
    occurred_at: datetime | None
    payload: Json | None


async def claim_webhook_delivery(
    conn: AsyncConnection, *, max_attempts: int | None
) -> DbOutput[ClaimWebhookDeliveryOutput]:
    result = await conn.execute(
        text("""with candidate as (
    select
        due.event_id,
        due.destination,
        due.attempt_count >= :max_attempts as exhausted,
        destination.url
    from event_deliveries as due
    join webhook_destinations as destination
        on destination.name = due.destination
    where due.status = 'pending'
        and due.next_attempt_at <= current_timestamp
    order by
        due.next_attempt_at,
        due.event_id,
        due.destination
    limit 1
    for update of due skip locked
)
update event_deliveries as delivery
set
    status = case
        when candidate.exhausted then 'failed'
        else 'pending'
    end,
    attempt_count = delivery.attempt_count + case
        when candidate.exhausted then 0
        else 1
    end,
    next_attempt_at = case
        when candidate.exhausted then null
        else current_timestamp + interval '30 seconds'
    end,
    failed_at = case
        when candidate.exhausted then current_timestamp
        else null
    end,
    last_error = case
        when candidate.exhausted then 'AttemptsExhausted'
        else delivery.last_error
    end,
    last_http_status = case
        when candidate.exhausted then null
        else delivery.last_http_status
    end
from candidate
join events as event using (event_id)
where delivery.event_id = candidate.event_id
    and delivery.destination = candidate.destination
returning
    delivery.status,
    delivery.event_id,
    delivery.destination,
    candidate.url,
    delivery.attempt_count,
    delivery.replay_generation,
    event.event_type,
    event.occurred_at,
    event.payload;
"""),
        {"max_attempts": max_attempts},
    )
    return DbOutput(ClaimWebhookDeliveryOutput(*row) for row in result)  # type: ignore


@dataclass
class CreateEventSourceOutput:
    source_id: Any | None
    name: str | None
    is_active: bool | None
    created_at: datetime | None


async def create_event_source(
    conn: AsyncConnection, *, source_id: Any | None, name: str | None
) -> DbOutput[CreateEventSourceOutput]:
    result = await conn.execute(
        text("""insert into event_sources (
    source_id,
    name
)
values (
    :source_id,
    :name
)
on conflict (name) do nothing
returning
    source_id,
    name,
    is_active,
    created_at;
"""),
        {"source_id": source_id, "name": name},
    )
    return DbOutput(CreateEventSourceOutput(*row) for row in result)  # type: ignore


@dataclass
class CreateWebhookDestinationOutput:
    name: str | None
    url: str | None
    is_active: bool | None
    created_at: datetime | None


async def create_webhook_destination(
    conn: AsyncConnection, *, name: str | None, url: str | None
) -> DbOutput[CreateWebhookDestinationOutput]:
    result = await conn.execute(
        text("""insert into webhook_destinations (
    name,
    url
)
values (
    :name,
    :url
)
on conflict (name) do nothing
returning
    name,
    url,
    is_active,
    created_at;
"""),
        {"name": name, "url": url},
    )
    return DbOutput(CreateWebhookDestinationOutput(*row) for row in result)  # type: ignore


@dataclass
class GetActiveEventSourceByApiKeyHashOutput:
    source_id: Any | None


async def get_active_event_source_by_api_key_hash(
    conn: AsyncConnection, *, api_key_hash: str | None
) -> DbOutput[GetActiveEventSourceByApiKeyHashOutput]:
    result = await conn.execute(
        text("""select source_id
from event_sources
where api_key_hash = :api_key_hash
  and is_active = true;
"""),
        {"api_key_hash": api_key_hash},
    )
    return DbOutput(GetActiveEventSourceByApiKeyHashOutput(*row) for row in result)  # type: ignore


@dataclass
class GetDeliveryMetricsOutput:
    pending_count: int | None
    oldest_delay_seconds: float | None


async def get_delivery_metrics(
    conn: AsyncConnection,
) -> DbOutput[GetDeliveryMetricsOutput]:
    result = await conn.execute(
        text("""select
    count(*) as pending_count,
    cast(
        greatest(
            extract(epoch from current_timestamp - min(next_attempt_at)),
            0
        ) as double precision
    ) as oldest_delay_seconds
from event_deliveries
where status = 'pending';
"""),
    )
    return DbOutput(GetDeliveryMetricsOutput(*row) for row in result)  # type: ignore


@dataclass
class GetEventByIdOutput:
    event_id: Any | None
    source_id: Any | None
    event_type: str | None
    occurred_at: datetime | None
    received_at: datetime | None
    payload: Json | None
    delivery_status: str | None
    attempt_count: int | None
    next_attempt_at: datetime | None
    last_error: str | None
    last_http_status: int | None
    failed_at: datetime | None


async def get_event_by_id(
    conn: AsyncConnection, *, event_id: Any | None
) -> DbOutput[GetEventByIdOutput]:
    result = await conn.execute(
        text("""select
    event.event_id,
    event.source_id,
    event.event_type,
    event.occurred_at,
    event.received_at,
    event.payload,
    delivery.status as delivery_status,
    delivery.attempt_count,
    delivery.next_attempt_at,
    delivery.last_error,
    delivery.last_http_status,
    delivery.failed_at
from events as event
-- An event has one delivery per destination. Show the one that needs attention.
left join lateral (
    select *
    from event_deliveries
    where event_id = event.event_id
    order by
        case status
            when 'failed' then 1
            when 'pending' then 2
            else 3
        end,
        destination
    limit 1
) as delivery on true
where event.event_id = :event_id;
"""),
        {"event_id": event_id},
    )
    return DbOutput(GetEventByIdOutput(*row) for row in result)  # type: ignore


@dataclass
class GetEventSourceOutput:
    source_id: Any | None
    name: str | None
    is_active: bool | None
    created_at: datetime | None


async def get_event_source(
    conn: AsyncConnection, *, source_id: Any | None
) -> DbOutput[GetEventSourceOutput]:
    result = await conn.execute(
        text("""select
    source_id,
    name,
    is_active,
    created_at
from event_sources
where source_id = :source_id;
"""),
        {"source_id": source_id},
    )
    return DbOutput(GetEventSourceOutput(*row) for row in result)  # type: ignore


@dataclass
class GetEventSourceStatsOutput:
    source_id: Any | None
    total_events: int | None
    delivered_events: int | None
    pending_events: int | None
    failed_events: int | None
    events_without_delivery: int | None


async def get_event_source_stats(
    conn: AsyncConnection, *, source_id: Any | None
) -> DbOutput[GetEventSourceStatsOutput]:
    result = await conn.execute(
        text("""with event_status as (
    select
        event.event_id,
        case
            when bool_or(delivery.status = 'failed') then 'failed'
            when bool_or(delivery.status = 'pending') then 'pending'
            else min(delivery.status)
        end as status
    from events as event
    left join event_deliveries as delivery using (event_id)
    where event.source_id = :source_id
    group by event.event_id
)
select
    source.source_id,
    count(event.event_id) as total_events,
    count(event.event_id) filter (
        where event.status = 'delivered'
    ) as delivered_events,
    count(event.event_id) filter (
        where event.status = 'pending'
    ) as pending_events,
    count(event.event_id) filter (
        where event.status = 'failed'
    ) as failed_events,
    count(event.event_id) filter (
        where event.status is null
    ) as events_without_delivery
from event_sources as source
left join event_status as event on true
where source.source_id = :source_id
group by source.source_id;
"""),
        {"source_id": source_id},
    )
    return DbOutput(GetEventSourceStatsOutput(*row) for row in result)  # type: ignore


@dataclass
class GetEventSourceTimelineOutput:
    minute: datetime | None
    event_count: int | None
    rejected_count: int | None
    analyzed_event_count: int | None
    is_anomaly: bool | None


async def get_event_source_timeline(
    conn: AsyncConnection,
    *,
    start_at: datetime | None,
    end_at: datetime | None,
    source_id: Any | None,
) -> DbOutput[GetEventSourceTimelineOutput]:
    result = await conn.execute(
        text("""select
    minutes.minute,
    coalesce(traffic.event_count, 0) as event_count,
    coalesce(rejection.rejected_count, 0) as rejected_count,
    analysis.event_count as analyzed_event_count,
    analysis.is_anomaly
from event_sources as source
cross join generate_series(
    cast(:start_at as timestamptz),
    cast(:end_at as timestamptz) - interval '1 minute',
    interval '1 minute'
) as minutes(minute)
left join (
    select
        date_trunc('minute', received_at, 'UTC') as minute,
        count(*) as event_count
    from events
    where source_id = :source_id
    and received_at >= :start_at
    and received_at < :end_at
    group by 1
) as traffic on traffic.minute = minutes.minute
left join event_source_rejections as rejection
    on rejection.source_id = source.source_id
    and rejection.minute = minutes.minute
left join event_source_analyses as analysis
    on analysis.source_id = source.source_id
    and analysis.minute = minutes.minute
where source.source_id = :source_id
order by minutes.minute;
"""),
        {"start_at": start_at, "end_at": end_at, "source_id": source_id},
    )
    return DbOutput(GetEventSourceTimelineOutput(*row) for row in result)  # type: ignore


@dataclass
class GetEventSourceTrafficOutput:
    minute: datetime | None
    event_count: int | None
    rejected_count: int | None


async def get_event_source_traffic(
    conn: AsyncConnection,
    *,
    start_at: datetime | None,
    end_at: datetime | None,
    source_id: Any | None,
) -> DbOutput[GetEventSourceTrafficOutput]:
    result = await conn.execute(
        text("""select
    minutes.minute,
    coalesce(traffic.event_count, 0) as event_count,
    coalesce(rejection.rejected_count, 0) as rejected_count
from event_sources as source
cross join generate_series(
    cast(:start_at as timestamptz),
    cast(:end_at as timestamptz) - interval '1 minute',
    interval '1 minute'
) as minutes(minute)
left join (
    select
        date_trunc('minute', received_at, 'UTC') as minute,
        count(*) as event_count
    from events
    where source_id = :source_id
        and received_at >= :start_at
        and received_at < :end_at
    group by 1
) as traffic
    on traffic.minute = minutes.minute
left join event_source_rejections as rejection
    on rejection.source_id = source.source_id
    and rejection.minute = minutes.minute
where source.source_id = :source_id
order by minutes.minute;
"""),
        {"start_at": start_at, "end_at": end_at, "source_id": source_id},
    )
    return DbOutput(GetEventSourceTrafficOutput(*row) for row in result)  # type: ignore


@dataclass
class HasIdenticalEventOutput:
    has_identical_event: bool | None


async def has_identical_event(
    conn: AsyncConnection,
    *,
    event_id: Any | None,
    event_type: str | None,
    occurred_at: datetime | None,
    payload: str | None,
    source_id: Any | None,
) -> DbOutput[HasIdenticalEventOutput]:
    result = await conn.execute(
        text("""select exists (
    select 1
    from events
    where event_id = :event_id
        and event_type = :event_type
        and occurred_at = :occurred_at
        and payload = :payload
        and source_id is not distinct from :source_id
) as has_identical_event;
"""),
        {
            "event_id": event_id,
            "event_type": event_type,
            "occurred_at": occurred_at,
            "payload": payload,
            "source_id": source_id,
        },
    )
    return DbOutput(HasIdenticalEventOutput(*row) for row in result)  # type: ignore


@dataclass
class HasNewerSourceAnalysisOutput:
    has_newer_analysis: bool | None


async def has_newer_source_analysis(
    conn: AsyncConnection, *, source_id: Any | None, minute: datetime | None
) -> DbOutput[HasNewerSourceAnalysisOutput]:
    result = await conn.execute(
        text("""select exists (
    select 1
    from event_source_analyses
    where source_id = :source_id
        and minute > :minute
) as has_newer_analysis;
"""),
        {"source_id": source_id, "minute": minute},
    )
    return DbOutput(HasNewerSourceAnalysisOutput(*row) for row in result)  # type: ignore


async def insert_alert_notification(
    conn: AsyncConnection,
    *,
    notification_id: Any | None,
    alert_id: Any | None,
    notification_type: str | None,
) -> None:
    await conn.execute(
        text("""insert into alert_notifications (
    notification_id,
    alert_id,
    notification_type
)
values (
    :notification_id,
    :alert_id,
    :notification_type
);
"""),
        {
            "notification_id": notification_id,
            "alert_id": alert_id,
            "notification_type": notification_type,
        },
    )


async def insert_delivery_attempt(
    conn: AsyncConnection,
    *,
    event_id: Any | None,
    destination: str | None,
    replay_generation: int | None,
    attempt_count: int | None,
    started_at: datetime | None,
    duration_ms: int | None,
    is_successful: bool | None,
    http_status: int | None,
    error_type: str | None,
) -> None:
    await conn.execute(
        text("""insert into event_delivery_attempts (
    event_id,
    destination,
    replay_generation,
    attempt_count,
    started_at,
    duration_ms,
    is_successful,
    http_status,
    error_type
)
values (
    :event_id,
    :destination,
    :replay_generation,
    :attempt_count,
    :started_at,
    :duration_ms,
    :is_successful,
    :http_status,
    :error_type
);
"""),
        {
            "event_id": event_id,
            "destination": destination,
            "replay_generation": replay_generation,
            "attempt_count": attempt_count,
            "started_at": started_at,
            "duration_ms": duration_ms,
            "is_successful": is_successful,
            "http_status": http_status,
            "error_type": error_type,
        },
    )


@dataclass
class InsertEventOutput:
    event_id: Any | None


async def insert_event(
    conn: AsyncConnection,
    *,
    event_id: Any | None,
    event_type: str | None,
    occurred_at: datetime | None,
    payload: str | None,
    source_id: Any | None,
) -> DbOutput[InsertEventOutput]:
    result = await conn.execute(
        text("""with new_event as (
    insert into events (
        event_id,
        event_type,
        occurred_at,
        payload,
        source_id
    )
    values (
        :event_id,
        :event_type,
        :occurred_at,
        :payload,
        :source_id
    )
    on conflict (event_id) do nothing
    returning event_id
),
new_deliveries as (
    insert into event_deliveries (
        event_id,
        destination
    )
    select
        new_event.event_id,
        destination.name
    from new_event
    cross join webhook_destinations as destination
    where destination.is_active
)
select event_id
from new_event;
"""),
        {
            "event_id": event_id,
            "event_type": event_type,
            "occurred_at": occurred_at,
            "payload": payload,
            "source_id": source_id,
        },
    )
    return DbOutput(InsertEventOutput(*row) for row in result)  # type: ignore


async def insert_event_source_alert(
    conn: AsyncConnection,
    *,
    alert_id: Any | None,
    source_id: Any | None,
    minute: datetime | None,
) -> None:
    await conn.execute(
        text("""insert into event_source_alerts (
    alert_id,
    source_id,
    started_at,
    last_anomaly_at
)
values (
    :alert_id,
    :source_id,
    :minute,
    :minute
);
"""),
        {"alert_id": alert_id, "source_id": source_id, "minute": minute},
    )


@dataclass
class InsertEventSourceAnalysisOutput:
    source_id: Any | None


async def insert_event_source_analysis(
    conn: AsyncConnection,
    *,
    source_id: Any | None,
    minute: datetime | None,
    event_count: int | None,
    score: float | None,
    threshold: float | None,
    is_anomaly: bool | None,
    model_hash: str | None,
) -> DbOutput[InsertEventSourceAnalysisOutput]:
    result = await conn.execute(
        text("""insert into event_source_analyses (
    source_id,
    minute,
    event_count,
    score,
    threshold,
    is_anomaly,
    model_hash
)
values (
    :source_id,
    :minute,
    :event_count,
    :score,
    :threshold,
    :is_anomaly,
    :model_hash
)
on conflict (source_id, minute) do nothing
returning source_id;
"""),
        {
            "source_id": source_id,
            "minute": minute,
            "event_count": event_count,
            "score": score,
            "threshold": threshold,
            "is_anomaly": is_anomaly,
            "model_hash": model_hash,
        },
    )
    return DbOutput(InsertEventSourceAnalysisOutput(*row) for row in result)  # type: ignore


@dataclass
class ListEventDeliveriesOutput:
    destination: str | None
    status: str | None
    attempt_count: int | None
    next_attempt_at: datetime | None
    last_error: str | None
    last_http_status: int | None
    failed_at: datetime | None


async def list_event_deliveries(
    conn: AsyncConnection, *, event_id: Any | None
) -> DbOutput[ListEventDeliveriesOutput]:
    result = await conn.execute(
        text("""select
    destination,
    status,
    attempt_count,
    next_attempt_at,
    last_error,
    last_http_status,
    failed_at
from event_deliveries
where event_id = :event_id
order by destination;
"""),
        {"event_id": event_id},
    )
    return DbOutput(ListEventDeliveriesOutput(*row) for row in result)  # type: ignore


@dataclass
class ListEventDeliveryAttemptsOutput:
    destination: str | None
    replay_generation: int | None
    attempt_count: int | None
    started_at: datetime | None
    duration_ms: int | None
    is_successful: bool | None
    http_status: int | None
    error_type: str | None


async def list_event_delivery_attempts(
    conn: AsyncConnection,
    *,
    event_id: Any | None,
    limit: int | None,
    offset: int | None,
) -> DbOutput[ListEventDeliveryAttemptsOutput]:
    result = await conn.execute(
        text("""select
    destination,
    replay_generation,
    attempt_count,
    started_at,
    duration_ms,
    is_successful,
    http_status,
    error_type
from event_delivery_attempts
where event_id = :event_id
order by
    destination,
    replay_generation,
    attempt_count
limit :limit
offset :offset;
"""),
        {"event_id": event_id, "limit": limit, "offset": offset},
    )
    return DbOutput(ListEventDeliveryAttemptsOutput(*row) for row in result)  # type: ignore


@dataclass
class ListEventSourceAlertsOutput:
    alert_id: Any | None
    source_id: Any | None
    started_at: datetime | None
    last_anomaly_at: datetime | None
    resolved_at: datetime | None
    created_at: datetime | None


async def list_event_source_alerts(
    conn: AsyncConnection,
    *,
    source_id: Any | None,
    status: str | None,
    cursor_started_at: datetime | None,
    cursor_alert_id: Any | None,
    limit: int | None,
) -> DbOutput[ListEventSourceAlertsOutput]:
    result = await conn.execute(
        text("""select
    alert_id,
    source_id,
    started_at,
    last_anomaly_at,
    resolved_at,
    created_at
from event_source_alerts
where source_id = :source_id
and (
    cast(:status as text) = 'all'
    or (:status = 'open' and resolved_at is null)
    or (:status = 'resolved' and resolved_at is not null)
)
and (
    cast(:cursor_started_at as timestamptz) is null
    or (started_at, alert_id) <
        (cast(:cursor_started_at as timestamptz), cast(:cursor_alert_id as uuid))
)
order by
    started_at desc,
    alert_id desc
limit :limit;
"""),
        {
            "source_id": source_id,
            "status": status,
            "cursor_started_at": cursor_started_at,
            "cursor_alert_id": cursor_alert_id,
            "limit": limit,
        },
    )
    return DbOutput(ListEventSourceAlertsOutput(*row) for row in result)  # type: ignore


@dataclass
class ListEventSourceAnalysesOutput:
    minute: datetime | None
    event_count: int | None
    score: float | None
    threshold: float | None
    is_anomaly: bool | None
    model_hash: str | None
    created_at: datetime | None


async def list_event_source_analyses(
    conn: AsyncConnection,
    *,
    source_id: Any | None,
    is_anomaly: bool | None,
    cursor_minute: datetime | None,
    limit: int | None,
) -> DbOutput[ListEventSourceAnalysesOutput]:
    result = await conn.execute(
        text("""select
    minute,
    event_count,
    score,
    threshold,
    is_anomaly,
    model_hash,
    created_at
from event_source_analyses
where source_id = :source_id
and (
    cast(:is_anomaly as boolean) is null
    or is_anomaly = :is_anomaly
)
and (
    cast(:cursor_minute as timestamptz) is null
    or minute < :cursor_minute
)
order by minute desc
limit :limit;
"""),
        {
            "source_id": source_id,
            "is_anomaly": is_anomaly,
            "cursor_minute": cursor_minute,
            "limit": limit,
        },
    )
    return DbOutput(ListEventSourceAnalysesOutput(*row) for row in result)  # type: ignore


@dataclass
class ListEventSourcesOutput:
    source_id: Any | None
    name: str | None
    is_active: bool | None
    created_at: datetime | None


async def list_event_sources(
    conn: AsyncConnection, *, limit: int | None, offset: int | None
) -> DbOutput[ListEventSourcesOutput]:
    result = await conn.execute(
        text("""select
    source_id,
    name,
    is_active,
    created_at
from event_sources
order by
    created_at desc,
    source_id desc
limit :limit
offset :offset;
"""),
        {"limit": limit, "offset": offset},
    )
    return DbOutput(ListEventSourcesOutput(*row) for row in result)  # type: ignore


@dataclass
class ListMissingSourceAnalysisMinutesOutput:
    minute: datetime | None


async def list_missing_source_analysis_minutes(
    conn: AsyncConnection,
    *,
    start_at: datetime | None,
    end_at: datetime | None,
    source_id: Any | None,
) -> DbOutput[ListMissingSourceAnalysisMinutesOutput]:
    result = await conn.execute(
        text("""select
    minutes.minute
from event_sources as source
cross join generate_series(
    cast(:start_at as timestamptz),
    cast(:end_at as timestamptz) - interval '1 minute',
    interval '1 minute'
) as minutes(minute)
left join event_source_analyses as analysis
    on analysis.source_id = source.source_id
    and analysis.minute = minutes.minute
where source.source_id = :source_id
    and source.is_active
    and source.created_at <= minutes.minute - interval '240 minutes'
    and analysis.minute is null
order by minutes.minute;
"""),
        {"start_at": start_at, "end_at": end_at, "source_id": source_id},
    )
    return DbOutput(ListMissingSourceAnalysisMinutesOutput(*row) for row in result)  # type: ignore


@dataclass
class ListRecentEventsOutput:
    event_id: Any | None
    source_id: Any | None
    event_type: str | None
    occurred_at: datetime | None
    received_at: datetime | None
    delivery_status: str | None
    attempt_count: int | None
    next_attempt_at: datetime | None
    last_error: str | None
    last_http_status: int | None
    failed_at: datetime | None


async def list_recent_events(
    conn: AsyncConnection,
    *,
    delivery_status: str | None,
    source_id: Any | None,
    event_type: str | None,
    cursor_received_at: datetime | None,
    cursor_event_id: Any | None,
    limit: int | None,
) -> DbOutput[ListRecentEventsOutput]:
    result = await conn.execute(
        text("""select
    event.event_id,
    event.source_id,
    event.event_type,
    event.occurred_at,
    event.received_at,
    delivery.status as delivery_status,
    delivery.attempt_count,
    delivery.next_attempt_at,
    delivery.last_error,
    delivery.last_http_status,
    delivery.failed_at
from events as event
-- An event has one delivery per destination. Show the one that needs attention.
left join lateral (
    select *
    from event_deliveries
    where event_id = event.event_id
    order by
        case status
            when 'failed' then 1
            when 'pending' then 2
            else 3
        end,
        destination
    limit 1
) as delivery on true
where (
    cast(:delivery_status as text) = 'all'
    or delivery.status = :delivery_status
)
and (
    cast(:source_id as uuid) is null
    or event.source_id = :source_id
)
and (
    cast(:event_type as text) is null
    or event.event_type = :event_type
)
and (
    cast(:cursor_received_at as timestamptz) is null
    or (event.received_at, event.event_id) <
        (cast(:cursor_received_at as timestamptz), cast(:cursor_event_id as uuid))
)
order by
    event.received_at desc,
    event.event_id desc
limit :limit;
"""),
        {
            "delivery_status": delivery_status,
            "source_id": source_id,
            "event_type": event_type,
            "cursor_received_at": cursor_received_at,
            "cursor_event_id": cursor_event_id,
            "limit": limit,
        },
    )
    return DbOutput(ListRecentEventsOutput(*row) for row in result)  # type: ignore


@dataclass
class ListWebhookDestinationsOutput:
    name: str | None
    url: str | None
    is_active: bool | None
    created_at: datetime | None


async def list_webhook_destinations(
    conn: AsyncConnection, *, limit: int | None, offset: int | None
) -> DbOutput[ListWebhookDestinationsOutput]:
    result = await conn.execute(
        text("""select
    name,
    url,
    is_active,
    created_at
from webhook_destinations
order by name
limit :limit
offset :offset;
"""),
        {"limit": limit, "offset": offset},
    )
    return DbOutput(ListWebhookDestinationsOutput(*row) for row in result)  # type: ignore


@dataclass
class LockActiveEventSourceOutput:
    source_id: Any | None


async def lock_active_event_source(
    conn: AsyncConnection, *, source_id: Any | None
) -> DbOutput[LockActiveEventSourceOutput]:
    result = await conn.execute(
        text("""select source_id
from event_sources
where source_id = :source_id
    and is_active
for update;
"""),
        {"source_id": source_id},
    )
    return DbOutput(LockActiveEventSourceOutput(*row) for row in result)  # type: ignore


@dataclass
class LockEventDeliveriesOutput:
    status: str | None


async def lock_event_deliveries(
    conn: AsyncConnection, *, event_id: Any | None
) -> DbOutput[LockEventDeliveriesOutput]:
    result = await conn.execute(
        text("""select status
from event_deliveries
where event_id = :event_id
order by destination
for update;
"""),
        {"event_id": event_id},
    )
    return DbOutput(LockEventDeliveriesOutput(*row) for row in result)  # type: ignore


@dataclass
class MarkAlertNotificationDeliveredOutput:
    notification_id: Any | None


async def mark_alert_notification_delivered(
    conn: AsyncConnection, *, notification_id: Any | None, attempt_count: int | None
) -> DbOutput[MarkAlertNotificationDeliveredOutput]:
    result = await conn.execute(
        text("""update alert_notifications
set
    status = 'delivered',
    delivered_at = current_timestamp,
    next_attempt_at = null,
    last_error = null,
    last_http_status = null,
    failed_at = null
where notification_id = :notification_id
    and status = 'pending'
    and attempt_count = :attempt_count
returning notification_id;
"""),
        {"notification_id": notification_id, "attempt_count": attempt_count},
    )
    return DbOutput(MarkAlertNotificationDeliveredOutput(*row) for row in result)  # type: ignore


@dataclass
class MarkWebhookDeliveredOutput:
    event_id: Any | None


async def mark_webhook_delivered(
    conn: AsyncConnection,
    *,
    event_id: Any | None,
    destination: str | None,
    attempt_count: int | None,
    replay_generation: int | None,
) -> DbOutput[MarkWebhookDeliveredOutput]:
    result = await conn.execute(
        text("""update event_deliveries
set
    status = 'delivered',
    next_attempt_at = null,
    last_error = null,
    last_http_status = null,
    failed_at = null
where event_id = :event_id
    and destination = :destination
    and status = 'pending'
    and attempt_count = :attempt_count
    and replay_generation = :replay_generation
returning event_id;
"""),
        {
            "event_id": event_id,
            "destination": destination,
            "attempt_count": attempt_count,
            "replay_generation": replay_generation,
        },
    )
    return DbOutput(MarkWebhookDeliveredOutput(*row) for row in result)  # type: ignore


@dataclass
class RecordAlertNotificationFailureOutput:
    status: str | None


async def record_alert_notification_failure(
    conn: AsyncConnection,
    *,
    retry_seconds: int | None,
    last_error: str | None,
    last_http_status: int | None,
    notification_id: Any | None,
    attempt_count: int | None,
) -> DbOutput[RecordAlertNotificationFailureOutput]:
    result = await conn.execute(
        text("""update alert_notifications
set
    status = case
        when cast(:retry_seconds as integer) is null then 'failed'
        else 'pending'
    end,
    next_attempt_at = current_timestamp
        + cast(:retry_seconds as integer) * interval '1 second',
    last_error = :last_error,
    last_http_status = :last_http_status,
    failed_at = case when cast(:retry_seconds as integer) is null then current_timestamp end
where notification_id = :notification_id
    and status = 'pending'
    and attempt_count = :attempt_count
returning status;
"""),
        {
            "retry_seconds": retry_seconds,
            "last_error": last_error,
            "last_http_status": last_http_status,
            "notification_id": notification_id,
            "attempt_count": attempt_count,
        },
    )
    return DbOutput(RecordAlertNotificationFailureOutput(*row) for row in result)  # type: ignore


async def record_source_rejections(
    conn: AsyncConnection,
    *,
    source_id: Any | None,
    minute: datetime | None,
    rejected_count: int | None,
) -> None:
    await conn.execute(
        text("""insert into event_source_rejections (
    source_id,
    minute,
    rejected_count
)
values (
    :source_id,
    :minute,
    :rejected_count
)
on conflict (source_id, minute) do update
set rejected_count = event_source_rejections.rejected_count + excluded.rejected_count;
"""),
        {"source_id": source_id, "minute": minute, "rejected_count": rejected_count},
    )


@dataclass
class RecordWebhookFailureOutput:
    status: str | None


async def record_webhook_failure(
    conn: AsyncConnection,
    *,
    retry_seconds: int | None,
    last_error: str | None,
    last_http_status: int | None,
    event_id: Any | None,
    destination: str | None,
    attempt_count: int | None,
    replay_generation: int | None,
) -> DbOutput[RecordWebhookFailureOutput]:
    result = await conn.execute(
        text("""update event_deliveries
set
    status = case
        when cast(:retry_seconds as integer) is null then 'failed'
        else 'pending'
    end,
    next_attempt_at = current_timestamp
        + cast(:retry_seconds as integer) * interval '1 second',
    last_error = :last_error,
    last_http_status = :last_http_status,
    failed_at = case when cast(:retry_seconds as integer) is null then current_timestamp end
where event_id = :event_id
    and destination = :destination
    and status = 'pending'
    and attempt_count = :attempt_count
    and replay_generation = :replay_generation
returning status;
"""),
        {
            "retry_seconds": retry_seconds,
            "last_error": last_error,
            "last_http_status": last_http_status,
            "event_id": event_id,
            "destination": destination,
            "attempt_count": attempt_count,
            "replay_generation": replay_generation,
        },
    )
    return DbOutput(RecordWebhookFailureOutput(*row) for row in result)  # type: ignore


async def replay_failed_deliveries(
    conn: AsyncConnection, *, event_id: Any | None
) -> None:
    await conn.execute(
        text("""update event_deliveries
set
    status = 'pending',
    attempt_count = 0,
    next_attempt_at = current_timestamp,
    last_error = null,
    last_http_status = null,
    failed_at = null,
    replay_generation = replay_generation + 1
where event_id = :event_id
    and status = 'failed';
"""),
        {"event_id": event_id},
    )


@dataclass
class ResolveEventSourceAlertOutput:
    alert_id: Any | None


async def resolve_event_source_alert(
    conn: AsyncConnection, *, minute: datetime | None, source_id: Any | None
) -> DbOutput[ResolveEventSourceAlertOutput]:
    result = await conn.execute(
        text("""update event_source_alerts
set resolved_at = :minute
where source_id = :source_id
    and resolved_at is null
    and last_anomaly_at < :minute
returning alert_id;
"""),
        {"minute": minute, "source_id": source_id},
    )
    return DbOutput(ResolveEventSourceAlertOutput(*row) for row in result)  # type: ignore


@dataclass
class UpdateEventSourceAlertOutput:
    alert_id: Any | None


async def update_event_source_alert(
    conn: AsyncConnection, *, minute: datetime | None, source_id: Any | None
) -> DbOutput[UpdateEventSourceAlertOutput]:
    result = await conn.execute(
        text("""update event_source_alerts
set last_anomaly_at = greatest(last_anomaly_at, :minute)
where source_id = :source_id
    and resolved_at is null
returning alert_id;
"""),
        {"minute": minute, "source_id": source_id},
    )
    return DbOutput(UpdateEventSourceAlertOutput(*row) for row in result)  # type: ignore


@dataclass
class UpdateEventSourceApiKeyOutput:
    source_id: Any | None


async def update_event_source_api_key(
    conn: AsyncConnection, *, api_key_hash: str | None, source_id: Any | None
) -> DbOutput[UpdateEventSourceApiKeyOutput]:
    result = await conn.execute(
        text("""update event_sources
set api_key_hash = :api_key_hash
where source_id = :source_id
returning source_id;
"""),
        {"api_key_hash": api_key_hash, "source_id": source_id},
    )
    return DbOutput(UpdateEventSourceApiKeyOutput(*row) for row in result)  # type: ignore


@dataclass
class UpdateEventSourceStatusOutput:
    source_id: Any | None
    name: str | None
    is_active: bool | None
    created_at: datetime | None


async def update_event_source_status(
    conn: AsyncConnection, *, is_active: bool | None, source_id: Any | None
) -> DbOutput[UpdateEventSourceStatusOutput]:
    result = await conn.execute(
        text("""update event_sources
set is_active = :is_active
where source_id = :source_id
returning
    source_id,
    name,
    is_active,
    created_at;
"""),
        {"is_active": is_active, "source_id": source_id},
    )
    return DbOutput(UpdateEventSourceStatusOutput(*row) for row in result)  # type: ignore


@dataclass
class UpdateWebhookDestinationOutput:
    name: str | None
    url: str | None
    is_active: bool | None
    created_at: datetime | None


async def update_webhook_destination(
    conn: AsyncConnection, *, url: str | None, is_active: bool | None, name: str | None
) -> DbOutput[UpdateWebhookDestinationOutput]:
    result = await conn.execute(
        text("""update webhook_destinations
set
    url = coalesce(:url, url),
    is_active = coalesce(:is_active, is_active)
where name = :name
returning
    name,
    url,
    is_active,
    created_at;
"""),
        {"url": url, "is_active": is_active, "name": name},
    )
    return DbOutput(UpdateWebhookDestinationOutput(*row) for row in result)  # type: ignore
