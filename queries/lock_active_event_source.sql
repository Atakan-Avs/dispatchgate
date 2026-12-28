select source_id
from event_sources
where source_id = :source_id
    and is_active
for update;
