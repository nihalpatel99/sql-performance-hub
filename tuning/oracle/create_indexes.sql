-- q1 (total_amount is included so the query never has to visit the table) and q3
CREATE INDEX ix_trips_pickup ON trips (pickup_at, total_amount);
-- q2 and q5 (no INCLUDE in Oracle, so total_amount is the last key column)
CREATE INDEX ix_trips_zone_pickup ON trips (pu_location_id, pickup_at, trip_id, total_amount);
-- q4
CREATE INDEX ix_trips_dispute ON trips (
  CASE WHEN payment_type = 4 THEN pickup_at END,
  CASE WHEN payment_type = 4 THEN trip_id END
);
