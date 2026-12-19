select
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
left join event_deliveries as delivery
    on delivery.event_id = event.event_id
    and delivery.destination = 'webhook'
where event.event_id = :event_id;
