insert into event_sources (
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
