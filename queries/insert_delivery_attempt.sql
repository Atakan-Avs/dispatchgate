insert into event_delivery_attempts (
    event_id,
    destination,
    replay_generation,
    attempt_count,
    started_at,
    duration_ms,
    is_successful,
    http_status,
    error_type
)
values (
    :event_id,
    :destination,
    :replay_generation,
    :attempt_count,
    :started_at,
    :duration_ms,
    :is_successful,
    :http_status,
    :error_type
);
