-- Same query. ix_trips_dispute holds only disputed trips, already in date order.
SELECT trip_id, pickup_at, pu_location_id, total_amount
FROM trips
WHERE payment_type = 4
ORDER BY pickup_at DESC, trip_id DESC
LIMIT 50;
