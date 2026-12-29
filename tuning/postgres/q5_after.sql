-- For each zone, jump to the end of its section of ix_trips_zone_pickup and read 3 rows.
SELECT t.pu_location_id, t.trip_id, t.pickup_at, t.total_amount
FROM zones z
CROSS JOIN LATERAL (
  SELECT pu_location_id, trip_id, pickup_at, total_amount
  FROM trips
  WHERE pu_location_id = z.location_id
  ORDER BY pickup_at DESC, trip_id DESC
  LIMIT 3
) t
ORDER BY t.pu_location_id, t.pickup_at DESC, t.trip_id DESC;
