with candidate as (
    select
        due.event_id,
        due.destination,
        due.attempt_count >= :max_attempts as exhausted,
        destination.url
    from event_deliveries as due
    join webhook_destinations as destination
        on destination.name = due.destination
    where due.status = 'pending'
        and due.next_attempt_at <= current_timestamp
    order by
        due.next_attempt_at,
        due.event_id,
        due.destination
    limit 1
    for update of due skip locked
)
update event_deliveries as delivery
set
    status = case
        when candidate.exhausted then 'failed'
        else 'pending'
    end,
    attempt_count = delivery.attempt_count + case
        when candidate.exhausted then 0
        else 1
    end,
    next_attempt_at = case
        when candidate.exhausted then null
        else current_timestamp + interval '30 seconds'
    end,
    failed_at = case
        when candidate.exhausted then current_timestamp
        else null
    end,
    last_error = case
        when candidate.exhausted then 'AttemptsExhausted'
        else delivery.last_error
    end,
    last_http_status = case
        when candidate.exhausted then null
        else delivery.last_http_status
    end
from candidate
join events as event using (event_id)
where delivery.event_id = candidate.event_id
    and delivery.destination = candidate.destination
returning
    delivery.status,
    delivery.event_id,
    delivery.destination,
    candidate.url,
    delivery.attempt_count,
    delivery.replay_generation,
    event.event_type,
    event.occurred_at,
    event.payload;
