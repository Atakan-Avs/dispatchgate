insert into event_source_analyses (
    source_id,
    minute,
    event_count,
    score,
    threshold,
    is_anomaly,
    model_hash
)
values (
    :source_id,
    :minute,
    :event_count,
    :score,
    :threshold,
    :is_anomaly,
    :model_hash
)
on conflict (source_id, minute) do nothing
returning source_id;
