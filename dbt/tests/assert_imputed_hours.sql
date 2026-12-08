-- Source gaps are filled in int_prices_hourly_filled (is_imputed = True)
-- Warn if any hour is imputed so the gaps are visible
-- Fail above 96 hours (full days for 2 zones): that points to a
-- broken load, not a normal source gap

{{ config(severity='error', warn_if='>0', error_if='>96')}}

SELECT timestamp_utc, bidding_zone
FROM  {{ ref ('int_prices_hourly_filled')}}
WHERE is_imputed