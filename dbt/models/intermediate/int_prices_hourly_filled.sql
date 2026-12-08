-- Intermediate: complete hourly grid per bidding zone
-- Hours missing at the source are filled with price from same hour
-- one week earlier nad flagged with is_imputed = true

{{config(materialized='table')}}

WITH bounds AS (
    SELECT MIN(timestamp_utc) AS first_hour,
           MAX(timestamp_utc) AS last_hour
    FROM {{ ref('stg_dayahead_prices')}}
),
hours AS (
    SELECT generate_series(first_hour,last_hour,INTERVAL '1 hour') AS timestamp_utc
    FROM bounds
),
grid AS (
    SELECT h.timestamp_utc, c.bidding_zone
    FROM hours h
    CROSS JOIN {{ ref('dim_country')}} c
),
joined AS (
    SELECT g.timestamp_utc, g.bidding_zone, s.price_eur_mwh
    FROM grid g
    LEFT JOIN {{ ref('stg_dayahead_prices')}} s
    ON s.timestamp_utc = g.timestamp_utc
    AND s.bidding_zone = g.bidding_zone
),
filled AS (
    SELECT
        timestamp_utc,
        bidding_zone,
        COALESCE(
            price_eur_mwh,
            LAG(price_eur_mwh,168) OVER (PARTITION BY bidding_zone ORDER BY timestamp_utc)
        ) AS price_eur_mwh,
        price_eur_mwh IS NULL AS is_imputed
    FROM joined
)

SELECT
    timestamp_utc,
    bidding_zone,
    (timestamp_utc AT TIME ZONE 'Europe/Berlin')::date                 AS date_local,
    EXTRACT(HOUR FROM timestamp_utc AT TIME ZONE 'Europe/Berlin')::int AS hour_local,
    price_eur_mwh,
    is_imputed
FROM filled