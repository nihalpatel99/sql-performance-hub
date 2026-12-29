CREATE TABLE IF NOT EXISTS etl_log (
  log_id     NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  logged_at  TIMESTAMP DEFAULT SYSTIMESTAMP,
  proc_name  VARCHAR2(100),
  status     VARCHAR2(10),
  row_count  NUMBER,
  message    VARCHAR2(4000)
);

-- Autonomous transaction: the log row is saved even when the caller rolls back.
CREATE OR REPLACE PROCEDURE write_etl_log(
  p_proc    IN VARCHAR2,
  p_status  IN VARCHAR2,
  p_rows    IN NUMBER,
  p_message IN VARCHAR2
) AS
  PRAGMA AUTONOMOUS_TRANSACTION;
BEGIN
  INSERT INTO etl_log (proc_name, status, row_count, message)
  VALUES (p_proc, p_status, p_rows, SUBSTR(p_message, 1, 1000));
  COMMIT;
END;
/

-- Rebuilds daily_revenue for p_from (included) up to p_to (not included).
-- Safe to rerun: MERGE updates or inserts, then DELETE removes rows that no
-- longer have any trips behind them (MERGE alone would leave those in place).
CREATE OR REPLACE PROCEDURE refresh_daily(
  p_from IN DATE,
  p_to   IN DATE
) AS
  v_rows NUMBER;
BEGIN
  IF p_from IS NULL OR p_to IS NULL OR p_from >= p_to THEN
    RAISE_APPLICATION_ERROR(-20001, 'p_from must be before p_to');
  END IF;

  MERGE INTO daily_revenue d
  USING (
    SELECT TRUNC(pickup_at)  AS trip_date,
           pu_location_id,
           COUNT(*)          AS trip_count,
           SUM(total_amount) AS revenue
    FROM trips
    WHERE pickup_at >= p_from AND pickup_at < p_to
    GROUP BY TRUNC(pickup_at), pu_location_id
  ) s
  ON (d.trip_date = s.trip_date AND d.pu_location_id = s.pu_location_id)
  WHEN MATCHED THEN
    UPDATE SET d.trips = s.trip_count, d.revenue = s.revenue
  WHEN NOT MATCHED THEN
    INSERT (trip_date, pu_location_id, trips, revenue)
    VALUES (s.trip_date, s.pu_location_id, s.trip_count, s.revenue);

  v_rows := SQL%ROWCOUNT;

  DELETE FROM daily_revenue d
  WHERE d.trip_date >= p_from AND d.trip_date < p_to
    AND NOT EXISTS (
      SELECT 1
      FROM trips t
      WHERE t.pickup_at >= p_from AND t.pickup_at < p_to
        AND TRUNC(t.pickup_at) = d.trip_date
        AND t.pu_location_id = d.pu_location_id
    );

  COMMIT;
  write_etl_log('refresh_daily', 'OK', v_rows,
                TO_CHAR(p_from, 'YYYY-MM-DD') || ' to ' || TO_CHAR(p_to, 'YYYY-MM-DD'));
EXCEPTION
  WHEN OTHERS THEN
    ROLLBACK;
    write_etl_log('refresh_daily', 'ERROR', NULL, DBMS_UTILITY.FORMAT_ERROR_STACK);
    RAISE;  -- pass the error on, so the caller knows the run failed
END;
/
