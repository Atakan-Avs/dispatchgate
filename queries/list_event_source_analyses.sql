select
    minute,
    event_count,
    score,
    threshold,
    is_anomaly,
    model_hash,
    created_at
from event_source_analyses
where source_id = :source_id
and (
    cast(:is_anomaly as boolean) is null
    or is_anomaly = :is_anomaly
)
and (
    cast(:cursor_minute as timestamptz) is null
    or minute < :cursor_minute
)
order by minute desc
limit :limit;
