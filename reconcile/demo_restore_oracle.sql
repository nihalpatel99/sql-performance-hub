-- Run on ORACLE only. Puts the 11 original trips back.
DELETE FROM trips WHERE trip_id IN (SELECT trip_id FROM recon_backup);

INSERT INTO trips SELECT * FROM recon_backup;

COMMIT;

DROP TABLE recon_backup PURGE;
