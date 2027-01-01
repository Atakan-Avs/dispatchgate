with event_status as (
    select
        event.event_id,
        case
            when bool_or(delivery.status = 'failed') then 'failed'
            when bool_or(delivery.status = 'pending') then 'pending'
            else min(delivery.status)
        end as status
    from events as event
    left join event_deliveries as delivery using (event_id)
    where event.source_id = :source_id
    group by event.event_id
)
select
    source.source_id,
    count(event.event_id) as total_events,
    count(event.event_id) filter (
        where event.status = 'delivered'
    ) as delivered_events,
    count(event.event_id) filter (
        where event.status = 'pending'
    ) as pending_events,
    count(event.event_id) filter (
        where event.status = 'failed'
    ) as failed_events,
    count(event.event_id) filter (
        where event.status is null
    ) as events_without_delivery
from event_sources as source
left join event_status as event on true
where source.source_id = :source_id
group by source.source_id;
