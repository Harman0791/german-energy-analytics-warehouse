-- Fact: complete hourly grid of load, solar and wind forecasts per bidding zone.
-- Missing hours are filled from the same hour in the most recent of the previous
-- three weeks that has data (is_imputed = true).
-- Residual load = load - solar - wind: the demand that conventional power plants must cover.

{{ config(materialized='table') }}

WITH bounds AS (
    SELECT MIN(timestamp_utc) AS first_hour,
           MAX(timestamp_utc) AS last_hour
    FROM {{ ref('int_fundamentals_hourly') }}
),

hours AS (
    SELECT generate_series(first_hour, last_hour, INTERVAL '1 hour') AS timestamp_utc
    FROM bounds
),

grid AS (
    SELECT h.timestamp_utc, c.bidding_zone
    FROM hours h
    CROSS JOIN {{ ref('dim_country') }} c
),

joined AS (
    SELECT g.timestamp_utc, g.bidding_zone,
           f.load_forecast_mw, f.solar_mw, f.wind_onshore_mw, f.wind_offshore_mw
    FROM grid g
    LEFT JOIN {{ ref('int_fundamentals_hourly') }} f
        ON  f.timestamp_utc = g.timestamp_utc
        AND f.bidding_zone  = g.bidding_zone
),

filled AS (
    SELECT
        timestamp_utc,
        bidding_zone,
        COALESCE(load_forecast_mw,
                 LAG(load_forecast_mw, 168) OVER w,
                 LAG(load_forecast_mw, 336) OVER w,
                 LAG(load_forecast_mw, 504) OVER w)  AS load_forecast_mw,
        COALESCE(solar_mw,
                 LAG(solar_mw, 168) OVER w,
                 LAG(solar_mw, 336) OVER w,
                 LAG(solar_mw, 504) OVER w)          AS solar_mw,
        COALESCE(wind_onshore_mw,
                 LAG(wind_onshore_mw, 168) OVER w,
                 LAG(wind_onshore_mw, 336) OVER w,
                 LAG(wind_onshore_mw, 504) OVER w)   AS wind_onshore_mw,
        COALESCE(wind_offshore_mw,
                 LAG(wind_offshore_mw, 168) OVER w,
                 LAG(wind_offshore_mw, 336) OVER w,
                 LAG(wind_offshore_mw, 504) OVER w)  AS wind_offshore_mw,
        (load_forecast_mw IS NULL OR solar_mw IS NULL
         OR wind_onshore_mw IS NULL OR wind_offshore_mw IS NULL) AS is_imputed
    FROM joined
    WINDOW w AS (PARTITION BY bidding_zone ORDER BY timestamp_utc)
)

SELECT
    timestamp_utc,
    bidding_zone,
    (timestamp_utc AT TIME ZONE 'Europe/Berlin')::date                 AS date_local,
    EXTRACT(HOUR FROM timestamp_utc AT TIME ZONE 'Europe/Berlin')::int AS hour_local,
    load_forecast_mw,
    solar_mw,
    wind_onshore_mw,
    wind_offshore_mw,
    load_forecast_mw - solar_mw - wind_onshore_mw - wind_offshore_mw   AS residual_load_mw,
    is_imputed
FROM filled