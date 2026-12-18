select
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
left join event_deliveries as delivery
    on delivery.event_id = event.event_id
    and delivery.destination = 'webhook'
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
order by
    event.received_at desc,
    event.event_id desc
limit :limit;
