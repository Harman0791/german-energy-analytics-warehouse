-- Feature table for the next-day price model (E5).
-- Grain: one row per timestamp_utc and bidding_zone.
-- Every feature is known before the day-ahead auction for that day closes (D-1, 12:00):
--   * load/wind/solar are day-ahead FORECASTS (never actual values)
--   * price lags of 24 h and 168 h come from auctions that have already happened
--   * the calendar (weekends, public holidays) is known years in advance
-- The target (price_eur_mwh) is only used as the label, never as an input.

{{ config(materialized='table') }}

WITH prices AS (
    SELECT timestamp_utc, bidding_zone, date_local, hour_local,
           price_eur_mwh, is_imputed
    FROM {{ ref('fct_dayahead_prices') }}
),

fundamentals AS (
    SELECT timestamp_utc, bidding_zone,
           load_forecast_mw,
           solar_mw,
           wind_onshore_mw + wind_offshore_mw AS wind_mw,
           residual_load_mw,
           is_imputed
    FROM {{ ref('fct_fundamentals_hourly') }}
)

SELECT
    p.timestamp_utc,
    p.bidding_zone,
    p.date_local,
    p.hour_local,
    EXTRACT(ISODOW FROM p.date_local)::int  AS weekday,      -- 1 = Monday ... 7 = Sunday

    -- calendar: known years in advance, so no leakage
    c.is_non_working_day::int               AS is_non_working_day,
    c24.is_non_working_day::int             AS prev_day_non_working,

    -- label
    p.price_eur_mwh,

    -- price history: same hour 1 day and 1 week earlier (exact timestamp join)
    p24.price_eur_mwh                       AS price_lag_24h,
    p168.price_eur_mwh                      AS price_lag_168h,

    -- day-ahead fundamentals for the same hour
    f.load_forecast_mw,
    f.solar_mw,
    f.wind_mw,
    f.residual_load_mw,

    -- same fundamentals 24 h earlier, to model day-over-day changes
    f24.load_forecast_mw                    AS load_forecast_lag_24h,
    f24.solar_mw                            AS solar_lag_24h,
    f24.wind_mw                             AS wind_lag_24h,
    f24.residual_load_mw                    AS residual_load_lag_24h,

    -- quality flag: the label or ANY input (incl. the 24 h / 168 h lags) was gap-filled
    (p.is_imputed OR f.is_imputed OR f24.is_imputed
     OR p24.is_imputed OR p168.is_imputed) AS has_imputed_values

FROM prices p
JOIN fundamentals f
  ON  f.timestamp_utc = p.timestamp_utc
  AND f.bidding_zone  = p.bidding_zone
LEFT JOIN prices p24
  ON  p24.bidding_zone  = p.bidding_zone
  AND p24.timestamp_utc = p.timestamp_utc - INTERVAL '24 hours'
LEFT JOIN prices p168
  ON  p168.bidding_zone  = p.bidding_zone
  AND p168.timestamp_utc = p.timestamp_utc - INTERVAL '168 hours'
LEFT JOIN fundamentals f24
  ON  f24.bidding_zone  = p.bidding_zone
  AND f24.timestamp_utc = p.timestamp_utc - INTERVAL '24 hours'
LEFT JOIN {{ ref('int_calendar_by_zone') }} c
  ON  c.date = p.date_local
  AND c.bidding_zone = p.bidding_zone
LEFT JOIN {{ ref('int_calendar_by_zone') }} c24
  ON  c24.date = p24.date_local
  AND c24.bidding_zone = p.bidding_zone
-- the first week has no lags; the model can't use those rows
WHERE p168.price_eur_mwh IS NOT NULL