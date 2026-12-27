select exists (
    select 1
    from event_source_analyses
    where source_id = :source_id
        and minute > :minute
) as has_newer_analysis;
