update event_deliveries
set
    status = 'pending',
    attempt_count = 0,
    next_attempt_at = current_timestamp,
    last_error = null,
    last_http_status = null,
    failed_at = null,
    replay_generation = replay_generation + 1
where event_id = :event_id
    and destination = 'webhook'
    and status = 'failed'
returning event_id;
