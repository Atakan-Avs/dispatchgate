update event_source_alerts
set resolved_at = :minute
where source_id = :source_id
    and resolved_at is null
    and last_anomaly_at < :minute
returning alert_id;
