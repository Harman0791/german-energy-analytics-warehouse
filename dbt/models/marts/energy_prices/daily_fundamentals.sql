-- Daily averages of load, solar, wind and residual load per bidding zone (local calendar day).
-- Used as inputs for price forecasting, next to daily_average_prices.

SELECT
    date_local                               AS date,
    bidding_zone,
    AVG(load_forecast_mw)                    AS avg_load_mw,
    AVG(solar_mw)                            AS avg_solar_mw,
    AVG(wind_onshore_mw + wind_offshore_mw)  AS avg_wind_mw,
    AVG(residual_load_mw)                    AS avg_residual_load_mw,
    COUNT(*) FILTER (WHERE is_imputed)       AS imputed_hours
FROM {{ ref('fct_fundamentals_hourly') }}
GROUP BY date_local, bidding_zone