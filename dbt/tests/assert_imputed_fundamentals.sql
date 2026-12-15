-- Source gaps in load/wind/solar are filled in fct_fundamentals_hourly (is_imputed = true).
-- Warn on any imputed hour; fail above 500 (that points to a broken load, not normal gaps).

{{ config(severity='error', warn_if='>0', error_if='>500') }}

SELECT timestamp_utc, bidding_zone
FROM {{ ref('fct_fundamentals_hourly') }}
WHERE is_imputed