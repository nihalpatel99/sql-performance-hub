-- For each zone, jump to the end of its section of ix_trips_zone_pickup and read 3 rows.
-- pu_location_id is in the inner ORDER BY so that it matches the index column order exactly.
-- It is the same value for every row of a zone, so it does not change the result, but without
-- it Oracle read and sorted all 11 million index entries.
SELECT t.pu_location_id, t.trip_id, t.pickup_at, t.total_amount
FROM zones z
CROSS JOIN LATERAL (
  SELECT /*+ INDEX_DESC(trips ix_trips_zone_pickup) */
         pu_location_id, trip_id, pickup_at, total_amount
  FROM trips
  WHERE pu_location_id = z.location_id
  ORDER BY pu_location_id DESC, pickup_at DESC, trip_id DESC
  FETCH FIRST 3 ROWS ONLY
) t
ORDER BY t.pu_location_id, t.pickup_at DESC, t.trip_id DESC;
