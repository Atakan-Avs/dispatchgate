insert into event_source_rejections (
    source_id,
    minute,
    rejected_count
)
values (
    :source_id,
    :minute,
    :rejected_count
)
on conflict (source_id, minute) do update
set rejected_count = event_source_rejections.rejected_count + excluded.rejected_count;
