-- Read the hour once and work out every zone's average in the same pass.
-- payment_type is filtered AFTER the average, so the average still covers all trips.
-- The hint is needed because Oracle overestimates the rows in this hour (38,807 against
-- 11,328 real ones) and can switch to a full table scan when statistics are refreshed.
WITH hour_trips AS (
  SELECT /*+ INDEX(trips ix_trips_pickup) */
         trip_id, pu_location_id, payment_type, total_amount,
         AVG(total_amount) OVER (PARTITION BY pu_location_id) AS zone_avg
  FROM trips
  WHERE pickup_at >= TIMESTAMP '2026-10-15 18:00:00'
    AND pickup_at <  TIMESTAMP '2026-10-15 19:00:00'
)
SELECT trip_id, pu_location_id, total_amount
FROM hour_trips
WHERE payment_type = 4
  AND total_amount > zone_avg
ORDER BY trip_id;