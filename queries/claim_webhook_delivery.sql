with candidate as (
    select
        event_id,
        destination,
        attempt_count >= :max_attempts as exhausted
    from event_deliveries
    where destination = 'webhook'
        and status = 'pending'
        and next_attempt_at <= current_timestamp
    order by
        next_attempt_at,
        event_id
    limit 1
    for update skip locked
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
    delivery.attempt_count,
    delivery.replay_generation,
    event.event_type,
    event.occurred_at,
    event.payload;
