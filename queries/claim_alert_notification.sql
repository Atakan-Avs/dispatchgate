with candidate as (
    select
        notification_id,
        alert_id,
        attempt_count >= :max_attempts as exhausted
    from alert_notifications as due
    where status = 'pending'
        and next_attempt_at <= current_timestamp
        and not (
            notification_type = 'resolved'
            and exists (
                select 1
                from alert_notifications as opened
                where opened.alert_id = due.alert_id
                    and opened.notification_type = 'opened'
                    and opened.status = 'pending'
            )
        )
    order by
        next_attempt_at,
        notification_id
    limit 1
    for update skip locked
)
update alert_notifications as notification
set
    status = case
        when candidate.exhausted then 'failed'
        else 'pending'
    end,
    attempt_count = notification.attempt_count + case
        when candidate.exhausted then 0
        else 1
    end,
    next_attempt_at = case
        when candidate.exhausted then null
        else current_timestamp + interval '30 seconds'
    end,
    failed_at = case
        when candidate.exhausted then current_timestamp
        else null
    end,
    last_error = case
        when candidate.exhausted then 'AttemptsExhausted'
        else notification.last_error
    end,
    last_http_status = case
        when candidate.exhausted then null
        else notification.last_http_status
    end
from candidate
join event_source_alerts as alert using (alert_id)
where notification.notification_id = candidate.notification_id
returning
    notification.notification_id,
    notification.alert_id,
    notification.notification_type,
    notification.status,
    notification.attempt_count,
    notification.created_at,
    alert.source_id,
    alert.started_at,
    alert.resolved_at;
