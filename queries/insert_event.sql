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
)
insert into event_deliveries (
    event_id,
    destination
)
select
    event_id,
    'webhook'
from new_event
returning event_id;
