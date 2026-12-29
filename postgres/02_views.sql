-- Trips with readable zone names. LEFT JOIN keeps trips whose zone is missing.
CREATE OR REPLACE VIEW v_trip_enriched AS
SELECT
  t.trip_id,
  t.pickup_at,
  t.dropoff_at,
  ROUND(EXTRACT(EPOCH FROM (t.dropoff_at - t.pickup_at)) / 60, 1) AS trip_minutes,
  pu.borough   AS pickup_borough,
  pu.zone_name AS pickup_zone,
  dz.borough   AS dropoff_borough,
  dz.zone_name AS dropoff_zone,
  t.payment_type,
  t.trip_distance,
  t.fare_amount,
  t.tip_amount,
  t.total_amount
FROM trips t
LEFT JOIN zones pu ON pu.location_id = t.pu_location_id
LEFT JOIN zones dz ON dz.location_id = t.do_location_id;

-- One row per pickup month.
CREATE OR REPLACE VIEW v_monthly_revenue AS
SELECT
  DATE_TRUNC('month', pickup_at)::date AS month_start,
  COUNT(*)                             AS trips,
  SUM(total_amount)                    AS revenue,
  SUM(tip_amount)                      AS tips,
  ROUND(AVG(total_amount), 2)          AS avg_total
FROM trips
GROUP BY DATE_TRUNC('month', pickup_at)::date;
