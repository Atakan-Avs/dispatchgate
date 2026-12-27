update alert_notifications
set
    status = 'delivered',
    delivered_at = current_timestamp,
    next_attempt_at = null,
    last_error = null,
    last_http_status = null,
    failed_at = null
where notification_id = :notification_id
    and status = 'pending'
    and attempt_count = :attempt_count
returning notification_id;
