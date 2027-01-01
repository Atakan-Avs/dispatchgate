update webhook_destinations
set
    url = coalesce(:url, url),
    is_active = coalesce(:is_active, is_active)
where name = :name
returning
    name,
    url,
    is_active,
    created_at;
