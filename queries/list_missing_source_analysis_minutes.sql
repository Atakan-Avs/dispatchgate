select
    minutes.minute
from event_sources as source
cross join generate_series(
    cast(:start_at as timestamptz),
    cast(:end_at as timestamptz) - interval '1 minute',
    interval '1 minute'
) as minutes(minute)
left join event_source_analyses as analysis
    on analysis.source_id = source.source_id
    and analysis.minute = minutes.minute
where source.source_id = :source_id
    and source.is_active
    and source.created_at <= minutes.minute - interval '240 minutes'
    and analysis.minute is null
order by minutes.minute;
