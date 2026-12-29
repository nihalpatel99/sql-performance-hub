CREATE TABLE zones (
  location_id   INT PRIMARY KEY,
  borough       VARCHAR(50),
  zone_name     VARCHAR(100),
  service_zone  VARCHAR(50)
);

CREATE TABLE trips (
  trip_id         BIGINT PRIMARY KEY,
  pickup_at       TIMESTAMP(0) NOT NULL,
  dropoff_at      TIMESTAMP(0),
  pu_location_id  INT REFERENCES zones,
  do_location_id  INT REFERENCES zones,
  passenger_count SMALLINT,
  payment_type    SMALLINT,
  trip_distance   NUMERIC(10,2),
  fare_amount     NUMERIC(10,2),
  tip_amount      NUMERIC(10,2),
  tolls_amount    NUMERIC(10,2),
  total_amount    NUMERIC(10,2)
);

CREATE TABLE daily_revenue (
  trip_date       DATE,
  pu_location_id  INT,
  trips           INT,
  revenue         NUMERIC(14,2),
  PRIMARY KEY (trip_date, pu_location_id)
);