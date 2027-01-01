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
