insert into webhook_destinations (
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
