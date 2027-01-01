update event_deliveries
set
    status = 'delivered',
    next_attempt_at = null,
    last_error = null,
    last_http_status = null,
    failed_at = null
where event_id = :event_id
    and destination = :destination
    and status = 'pending'
    and attempt_count = :attempt_count
    and replay_generation = :replay_generation
returning event_id;
