select status
from event_deliveries
where event_id = :event_id
    and destination = 'webhook'
for update;
