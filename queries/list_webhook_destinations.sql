select
    name,
    url,
    is_active,
    created_at
from webhook_destinations
order by name
limit :limit
offset :offset;
