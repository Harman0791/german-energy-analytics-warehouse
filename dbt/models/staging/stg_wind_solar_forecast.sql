-- Staging: day-ahead wind and solar forecast in MW, one row per hour, bidding zone and source (UTC)

WITH source AS (
    SELECT * FROM {{ source('energy_raw', 'raw_wind_solar_forecast') }}
)

SELECT
    timestamp_utc,
    bidding_zone,
    source,
    forecast_mw
FROM source