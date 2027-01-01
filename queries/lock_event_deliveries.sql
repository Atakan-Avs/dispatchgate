select status
from event_deliveries
where event_id = :event_id
order by destination
for update;
