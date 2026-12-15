-- Staging: day-ahead load forecast in MW, one row per hour and bidding zone (UTC)

WITH source AS (
    SELECT * FROM {{ source('energy_raw', 'raw_load_forecast') }}
)

SELECT
    timestamp_utc,
    bidding_zone,
    load_forecast_mw
FROM source