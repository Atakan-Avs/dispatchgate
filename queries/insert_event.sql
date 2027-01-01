with new_event as (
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
