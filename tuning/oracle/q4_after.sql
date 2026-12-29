-- Oracle has no partial index. The CASE is NULL for other payment types, and Oracle leaves
-- all-NULL keys out of the index. The query must repeat the same expressions to use it.
SELECT trip_id, pickup_at, pu_location_id, total_amount
FROM trips
WHERE CASE WHEN payment_type = 4 THEN pickup_at END IS NOT NULL
ORDER BY CASE WHEN payment_type = 4 THEN pickup_at END DESC,
         CASE WHEN payment_type = 4 THEN trip_id END DESC
FETCH FIRST 50 ROWS ONLY;
