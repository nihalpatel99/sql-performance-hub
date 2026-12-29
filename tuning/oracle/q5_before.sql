-- Latest 3 trips per zone. Numbers every trip in the table, then discards almost all of them.
SELECT pu_location_id, trip_id, pickup_at, total_amount
FROM (
  SELECT pu_location_id, trip_id, pickup_at, total_amount,
         ROW_NUMBER() OVER (
           PARTITION BY pu_location_id ORDER BY pickup_at DESC, trip_id DESC
         ) AS rn
  FROM trips
) x
WHERE rn <= 3
ORDER BY pu_location_id, pickup_at DESC, trip_id DESC;
