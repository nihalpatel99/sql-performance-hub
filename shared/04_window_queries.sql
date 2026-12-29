-- Standard SQL: the same file runs on PostgreSQL and Oracle.
-- Change the dates if you loaded different months.

-- 1. 7-day rolling average of daily revenue.
--    days_in_window is below 7 for the first six days, so those averages are partial.
WITH daily AS (
  SELECT trip_date, SUM(revenue) AS revenue
  FROM daily_revenue
  WHERE trip_date >= DATE '2026-08-01' AND trip_date < DATE '2026-11-01'
  GROUP BY trip_date
)
SELECT
  trip_date,
  revenue,
  ROUND(AVG(revenue) OVER (
    ORDER BY trip_date RANGE BETWEEN INTERVAL '6' DAY PRECEDING AND CURRENT ROW
  ), 2) AS avg_7_day,
  COUNT(*) OVER (
    ORDER BY trip_date RANGE BETWEEN INTERVAL '6' DAY PRECEDING AND CURRENT ROW
  ) AS days_in_window
FROM daily
ORDER BY trip_date;

-- 2. Month-on-month change. The first month has nothing before it, so it shows NULL.
WITH m AS (
  SELECT month_start, trips, revenue,
         LAG(revenue) OVER (ORDER BY month_start) AS prev_revenue
  FROM v_monthly_revenue
  WHERE month_start >= DATE '2026-08-01' AND month_start < DATE '2026-11-01'
)
SELECT month_start, trips, revenue, prev_revenue,
       ROUND(100 * (revenue - prev_revenue) / NULLIF(prev_revenue, 0), 1) AS change_pct
FROM m
ORDER BY month_start;

-- 3. Top 3 pickup zones in each borough, with their citywide rank.
WITH zone_rev AS (
  SELECT z.location_id, z.borough, z.zone_name, SUM(d.revenue) AS revenue
  FROM daily_revenue d
  JOIN zones z ON z.location_id = d.pu_location_id
  WHERE d.trip_date >= DATE '2026-08-01' AND d.trip_date < DATE '2026-11-01'
  GROUP BY z.location_id, z.borough, z.zone_name
),
ranked AS (
  SELECT borough, zone_name, revenue,
         RANK() OVER (PARTITION BY borough ORDER BY revenue DESC) AS borough_rank,
         RANK() OVER (ORDER BY revenue DESC)                      AS city_rank
  FROM zone_rev
)
SELECT borough, zone_name, revenue, borough_rank, city_rank
FROM ranked
WHERE borough_rank <= 3
ORDER BY borough, borough_rank;
