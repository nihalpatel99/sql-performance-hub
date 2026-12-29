CREATE TABLE IF NOT EXISTS etl_log (
  log_id     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  logged_at  TIMESTAMP DEFAULT clock_timestamp(),
  proc_name  VARCHAR(100),
  status     VARCHAR(10),
  row_count  BIGINT,
  message    VARCHAR(4000)
);

-- Rebuilds daily_revenue for p_from (included) up to p_to (not included).
-- Safe to rerun: old rows for the range are deleted first. If anything fails,
-- PostgreSQL undoes the whole call, so the old rows come back.
CREATE OR REPLACE PROCEDURE refresh_daily(p_from DATE, p_to DATE)
LANGUAGE plpgsql
AS $$
DECLARE
  v_rows BIGINT;
BEGIN
  IF p_from IS NULL OR p_to IS NULL OR p_from >= p_to THEN
    RAISE EXCEPTION 'p_from (%) must be before p_to (%)', p_from, p_to;
  END IF;

  DELETE FROM daily_revenue
  WHERE trip_date >= p_from AND trip_date < p_to;

  INSERT INTO daily_revenue (trip_date, pu_location_id, trips, revenue)
  SELECT pickup_at::date, pu_location_id, COUNT(*), SUM(total_amount)
  FROM trips
  WHERE pickup_at >= p_from AND pickup_at < p_to
  GROUP BY pickup_at::date, pu_location_id;

  GET DIAGNOSTICS v_rows = ROW_COUNT;

  INSERT INTO etl_log (proc_name, status, row_count, message)
  VALUES ('refresh_daily', 'OK', v_rows, p_from || ' to ' || p_to);
END;
$$;
