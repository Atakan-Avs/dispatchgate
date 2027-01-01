select
    count(*) as pending_count,
    cast(
        greatest(
            extract(epoch from current_timestamp - min(next_attempt_at)),
            0
        ) as double precision
    ) as oldest_delay_seconds
from event_deliveries
where destination = 'webhook'
    and status = 'pending';
