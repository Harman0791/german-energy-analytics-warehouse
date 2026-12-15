-- Intermediate: load, solar and wind forecasts side by side, one row per hour and bidding zone.
-- Zones that never report offshore wind (e.g. Spain) have none, so their offshore value is 0.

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

offshore_zones AS (
    SELECT bidding_zone, BOOL_OR(source = 'wind_offshore') AS has_offshore
    FROM {{ ref('stg_wind_solar_forecast') }}
    GROUP BY bidding_zone
)

SELECT
    COALESCE(l.timestamp_utc, w.timestamp_utc) AS timestamp_utc,
    COALESCE(l.bidding_zone, w.bidding_zone)   AS bidding_zone,
    l.load_forecast_mw,
    w.solar_mw,
    w.wind_onshore_mw,
    CASE WHEN o.has_offshore THEN w.wind_offshore_mw ELSE 0 END AS wind_offshore_mw
FROM load l
FULL OUTER JOIN wind_solar w
    ON  l.timestamp_utc = w.timestamp_utc
    AND l.bidding_zone  = w.bidding_zone
LEFT JOIN offshore_zones o
    ON o.bidding_zone = COALESCE(l.bidding_zone, w.bidding_zone)