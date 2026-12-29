-- One month of revenue for zone 132 (JFK Airport). Reads the whole table.
SELECT COUNT(*) AS trips, SUM(total_amount) AS revenue
FROM trips
WHERE pu_location_id = 132
  AND pickup_at >= DATE '2026-10-01'
  AND pickup_at <  DATE '2026-11-01';
