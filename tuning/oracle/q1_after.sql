-- Same question as a date range on the bare column. Uses ix_trips_pickup.
SELECT COUNT(*) AS trips, SUM(total_amount) AS revenue
FROM trips
WHERE pickup_at >= DATE '2026-10-15'
  AND pickup_at <  DATE '2026-10-16';
