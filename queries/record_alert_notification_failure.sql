update alert_notifications
set
    status = case
        when cast(:retry_seconds as integer) is null then 'failed'
        else 'pending'
    end,
    next_attempt_at = current_timestamp
        + cast(:retry_seconds as integer) * interval '1 second',
    last_error = :last_error,
    last_http_status = :last_http_status,
    failed_at = case when cast(:retry_seconds as integer) is null then current_timestamp end
where notification_id = :notification_id
    and status = 'pending'
    and attempt_count = :attempt_count
returning status;
