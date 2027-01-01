select
    destination,
    replay_generation,
    attempt_count,
    started_at,
    duration_ms,
    is_successful,
    http_status,
    error_type
from event_delivery_attempts
where event_id = :event_id
order by
    destination,
    replay_generation,
    attempt_count
limit :limit
offset :offset;
