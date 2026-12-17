select source_id
from event_sources
where api_key_hash = :api_key_hash
  and is_active = true;
