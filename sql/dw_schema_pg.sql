-- NYC taxi star schema for PostgreSQL (column order matches the DuckDB CSV export)
DROP TABLE IF EXISTS fact_trips, etl_rejects, dim_date, dim_zone, dim_vendor, dim_rate_code, dim_payment CASCADE;

CREATE TABLE dim_date (
    date_key     INTEGER PRIMARY KEY,
    full_date    DATE NOT NULL,
    year         SMALLINT NOT NULL,
    quarter      SMALLINT NOT NULL,
    month        SMALLINT NOT NULL,
    month_name   VARCHAR NOT NULL,
    day_of_month SMALLINT NOT NULL,
    day_of_week  SMALLINT NOT NULL,
    day_name     VARCHAR NOT NULL,
    is_weekend   BOOLEAN NOT NULL
);

CREATE TABLE dim_zone (
    zone_key     INTEGER PRIMARY KEY,
    borough      VARCHAR,
    zone_name    VARCHAR,
    service_zone VARCHAR
);

CREATE TABLE dim_vendor (
    vendor_key  INTEGER PRIMARY KEY,
    vendor_name VARCHAR NOT NULL
);

CREATE TABLE dim_rate_code (
    rate_code_key  INTEGER PRIMARY KEY,
    rate_code_name VARCHAR NOT NULL
);

CREATE TABLE dim_payment (
    payment_type_key  INTEGER PRIMARY KEY,
    payment_type_name VARCHAR NOT NULL
);

CREATE TABLE fact_trips (
    trip_id               BIGINT NOT NULL,
    pickup_date_key       INTEGER NOT NULL,
    pickup_hour           SMALLINT NOT NULL,
    pickup_datetime       TIMESTAMP NOT NULL,
    dropoff_datetime      TIMESTAMP NOT NULL,
    pickup_zone_key       INTEGER NOT NULL,
    dropoff_zone_key      INTEGER NOT NULL,
    vendor_key            INTEGER NOT NULL,
    rate_code_key         INTEGER NOT NULL,
    payment_type_key      INTEGER NOT NULL,
    passenger_count       SMALLINT,
    trip_distance         NUMERIC(10,2),
    duration_min          NUMERIC(10,2),
    fare_amount           NUMERIC(10,2),
    extra                 NUMERIC(10,2),
    mta_tax               NUMERIC(10,2),
    tip_amount            NUMERIC(10,2),
    tolls_amount          NUMERIC(10,2),
    improvement_surcharge NUMERIC(10,2),
    congestion_surcharge  NUMERIC(10,2),
    airport_fee           NUMERIC(10,2),
    cbd_congestion_fee    NUMERIC(10,2),
    total_amount          NUMERIC(10,2),
    is_adjustment         BOOLEAN NOT NULL,
    is_zero_distance      BOOLEAN NOT NULL
);

CREATE TABLE etl_rejects (
    trip_id          BIGINT,
    reject_reason    VARCHAR NOT NULL,
    pickup_datetime  TIMESTAMP,
    dropoff_datetime TIMESTAMP,
    vendor_id        INTEGER,
    pu_location_id   INTEGER,
    do_location_id   INTEGER,
    trip_distance    DOUBLE PRECISION,
    total_amount     DOUBLE PRECISION
);
