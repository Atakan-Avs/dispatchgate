select
    destination,
    status,
    attempt_count,
    next_attempt_at,
    last_error,
    last_http_status,
    failed_at
from event_deliveries
where event_id = :event_id
order by destination;
