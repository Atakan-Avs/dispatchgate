select exists (
    select 1
    from events
    where event_id = :event_id
        and event_type = :event_type
        and occurred_at = :occurred_at
        and payload = :payload
        and source_id is not distinct from :source_id
) as has_identical_event;
