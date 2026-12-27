select
    alert_id,
    source_id,
    started_at,
    last_anomaly_at,
    resolved_at,
    created_at
from event_source_alerts
where source_id = :source_id
and (
    cast(:status as text) = 'all'
    or (:status = 'open' and resolved_at is null)
    or (:status = 'resolved' and resolved_at is not null)
)
and (
    cast(:cursor_started_at as timestamptz) is null
    or (started_at, alert_id) <
        (cast(:cursor_started_at as timestamptz), cast(:cursor_alert_id as uuid))
)
order by
    started_at desc,
    alert_id desc
limit :limit;
