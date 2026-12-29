CREATE TABLE zones (
  location_id   NUMBER(5) PRIMARY KEY,
  borough       VARCHAR2(50),
  zone_name     VARCHAR2(100),
  service_zone  VARCHAR2(50)
);

CREATE TABLE trips (
  trip_id         NUMBER(19) PRIMARY KEY,
  pickup_at       TIMESTAMP(0) NOT NULL,
  dropoff_at      TIMESTAMP(0),
  pu_location_id  NUMBER(5) REFERENCES zones,
  do_location_id  NUMBER(5) REFERENCES zones,
  passenger_count NUMBER(3),
  payment_type    NUMBER(2),
  trip_distance   NUMBER(10,2),
  fare_amount     NUMBER(10,2),
  tip_amount      NUMBER(10,2),
  tolls_amount    NUMBER(10,2),
  total_amount    NUMBER(10,2)
);

CREATE TABLE daily_revenue (
  trip_date       DATE,
  pu_location_id  NUMBER(5),
  trips           NUMBER(10),
  revenue         NUMBER(14,2),
  PRIMARY KEY (trip_date, pu_location_id)
);