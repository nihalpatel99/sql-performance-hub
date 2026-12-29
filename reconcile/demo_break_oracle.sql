-- Run on ORACLE only, and only once before restoring.
-- Damages 11 trips on purpose so reconcile.py has something to find.

-- Keep a copy of the 11 trips first
CREATE TABLE recon_backup AS
SELECT * FROM trips
WHERE pickup_at >= DATE '2026-10-15' AND pickup_at < DATE '2026-10-16'
ORDER BY trip_id
FETCH FIRST 11 ROWS ONLY;

-- Change one fare
UPDATE trips
SET fare_amount = fare_amount + 10, total_amount = total_amount + 10
WHERE trip_id = (SELECT MAX(trip_id) FROM recon_backup);

-- Delete the other 10 trips
DELETE FROM trips
WHERE trip_id IN (SELECT trip_id FROM recon_backup)
  AND trip_id <> (SELECT MAX(trip_id) FROM recon_backup);

COMMIT;
