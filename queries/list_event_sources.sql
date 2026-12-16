select
    source_id,
    name,
    is_active,
    created_at
from event_sources
order by
    created_at desc,
    source_id desc
limit :limit
offset :offset;
