-- Revenue for one day. The function hides pickup_at, so an index on it cannot be used.
SELECT COUNT(*) AS trips, SUM(total_amount) AS revenue
FROM trips
WHERE DATE_TRUNC('day', pickup_at) = DATE '2026-10-15';
