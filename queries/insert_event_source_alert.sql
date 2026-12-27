insert into event_source_alerts (
    alert_id,
    source_id,
    started_at,
    last_anomaly_at
)
values (
    :alert_id,
    :source_id,
    :minute,
    :minute
);
