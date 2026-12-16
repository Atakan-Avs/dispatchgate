update event_sources
set is_active = :is_active
where source_id = :source_id
returning
    source_id,
    name,
    is_active,
    created_at;
