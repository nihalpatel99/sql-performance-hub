-- q1 and q3
CREATE INDEX ix_trips_pickup ON trips (pickup_at);
-- q2 and q5
CREATE INDEX ix_trips_zone_pickup ON trips (pu_location_id, pickup_at, trip_id) INCLUDE (total_amount);
-- q4
CREATE INDEX ix_trips_dispute ON trips (pickup_at, trip_id) WHERE payment_type = 4;
