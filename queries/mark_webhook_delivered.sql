update event_deliveries
set
    status = 'delivered',
    next_attempt_at = null,
    last_error = null,
    last_http_status = null,
    failed_at = null
where event_id = :event_id
    and destination = 'webhook'
    and status = 'pending'
    and attempt_count = :attempt_count
returning event_id;
