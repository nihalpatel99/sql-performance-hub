-- Disputed trips from 18:00 to 19:00 that cost more than their zone's average for that hour.
-- The inner query depends on the outer row, so it may run once per disputed trip.
SELECT t.trip_id, t.pu_location_id, t.total_amount
FROM trips t
WHERE t.payment_type = 4
  AND t.pickup_at >= TIMESTAMP '2026-10-15 18:00:00'
  AND t.pickup_at <  TIMESTAMP '2026-10-15 19:00:00'
  AND t.total_amount > (
    SELECT AVG(a.total_amount)
    FROM trips a
    WHERE a.pu_location_id = t.pu_location_id
      AND a.pickup_at >= TIMESTAMP '2026-10-15 18:00:00'
      AND a.pickup_at <  TIMESTAMP '2026-10-15 19:00:00'
  )
ORDER BY t.trip_id;
