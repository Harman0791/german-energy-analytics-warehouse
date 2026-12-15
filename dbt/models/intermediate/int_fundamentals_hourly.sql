-- Intermediate: load, solar and wind forecasts side by side, one row per hour and bidding zone.
-- Offshore wind is 0 where it does not exist or was not reported yet:
--   * zones without offshore wind (Spain) never report it
--   * France reports it only from 7 Aug 2023; earlier hours are treated as 0 (documented assumption)

WITH load AS (
    SELECT timestamp_utc, bidding_zone, load_forecast_mw
    FROM {{ ref('stg_load_forecast') }}
),

wind_solar AS (
    SELECT
        timestamp_utc,
        bidding_zone,
        MAX(forecast_mw) FILTER (WHERE source = 'solar')         AS solar_mw,
        MAX(forecast_mw) FILTER (WHERE source = 'wind_onshore')  AS wind_onshore_mw,
        MAX(forecast_mw) FILTER (WHERE source = 'wind_offshore') AS wind_offshore_mw
    FROM {{ ref('stg_wind_solar_forecast') }}
    GROUP BY timestamp_utc, bidding_zone
),

offshore_start AS (
    SELECT bidding_zone,
           MIN(timestamp_utc) FILTER (WHERE source = 'wind_offshore') AS first_offshore_hour
    FROM {{ ref('stg_wind_solar_forecast') }}
    GROUP BY bidding_zone
)

SELECT
    COALESCE(l.timestamp_utc, w.timestamp_utc) AS timestamp_utc,
    COALESCE(l.bidding_zone, w.bidding_zone)   AS bidding_zone,
    l.load_forecast_mw,
    w.solar_mw,
    w.wind_onshore_mw,
    CASE
        WHEN o.first_offshore_hour IS NULL THEN 0
        WHEN COALESCE(l.timestamp_utc, w.timestamp_utc) < o.first_offshore_hour THEN 0
        ELSE w.wind_offshore_mw
    END AS wind_offshore_mw
FROM load l
FULL OUTER JOIN wind_solar w
    ON  l.timestamp_utc = w.timestamp_utc
    AND l.bidding_zone  = w.bidding_zone
LEFT JOIN offshore_start o
    ON o.bidding_zone = COALESCE(l.bidding_zone, w.bidding_zone)