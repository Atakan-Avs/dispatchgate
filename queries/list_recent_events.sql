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
