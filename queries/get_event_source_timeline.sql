select
    minutes.minute,
    coalesce(traffic.event_count, 0) as event_count,
    coalesce(rejection.rejected_count, 0) as rejected_count,
    analysis.event_count as analyzed_event_count,
    analysis.is_anomaly
from event_sources as source
cross join generate_series(
    cast(:start_at as timestamptz),
    cast(:end_at as timestamptz) - interval '1 minute',
    interval '1 minute'
) as minutes(minute)
left join (
    select
        date_trunc('minute', received_at, 'UTC') as minute,
        count(*) as event_count
    from events
    where source_id = :source_id
    and received_at >= :start_at
    and received_at < :end_at
    group by 1
) as traffic on traffic.minute = minutes.minute
left join event_source_rejections as rejection
    on rejection.source_id = source.source_id
    and rejection.minute = minutes.minute
left join event_source_analyses as analysis
    on analysis.source_id = source.source_id
    and analysis.minute = minutes.minute
where source.source_id = :source_id
order by minutes.minute;
