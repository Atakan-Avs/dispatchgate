update event_source_alerts
set last_anomaly_at = greatest(last_anomaly_at, :minute)
where source_id = :source_id
    and resolved_at is null
returning alert_id;
