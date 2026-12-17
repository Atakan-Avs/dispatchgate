update event_sources
set api_key_hash = :api_key_hash
where source_id = :source_id
returning source_id;
