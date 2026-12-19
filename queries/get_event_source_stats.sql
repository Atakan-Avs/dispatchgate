select
    source.source_id,
    count(event.event_id) as total_events,
    count(event.event_id) filter (
        where delivery.status = 'delivered'
    ) as delivered_events,
    count(event.event_id) filter (
        where delivery.status = 'pending'
    ) as pending_events,
    count(event.event_id) filter (
        where delivery.status = 'failed'
    ) as failed_events,
    count(event.event_id) filter (
        where delivery.event_id is null
    ) as events_without_delivery
from event_sources as source
left join events as event
    on event.source_id = source.source_id
left join event_deliveries as delivery
    on delivery.event_id = event.event_id
    and delivery.destination = 'webhook'
where source.source_id = :source_id
group by source.source_id;
