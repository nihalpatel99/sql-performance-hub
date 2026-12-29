-- Same query. ix_trips_zone_pickup holds every column it needs, so the table is not read.
SELECT COUNT(*) AS trips, SUM(total_amount) AS revenue
FROM trips
WHERE pu_location_id = 132
  AND pickup_at >= DATE '2026-10-01'
  AND pickup_at <  DATE '2026-11-01';
