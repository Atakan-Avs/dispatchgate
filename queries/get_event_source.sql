select
    source_id,
    name,
    is_active,
    created_at
from event_sources
where source_id = :source_id;
