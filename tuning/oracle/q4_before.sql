-- Latest 50 disputed trips. Reads and sorts far more rows than it returns.
SELECT trip_id, pickup_at, pu_location_id, total_amount
FROM trips
WHERE payment_type = 4
ORDER BY pickup_at DESC, trip_id DESC
FETCH FIRST 50 ROWS ONLY;
