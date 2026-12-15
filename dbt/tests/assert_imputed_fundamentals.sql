-- Source gaps in load/wind/solar are filled in fct_fundamentals_hourly (is_imputed = true).
-- Baseline (Dec 2026): 703 imputed hours (~0.5%), mostly Spain.
-- Warn on any imputed hour; fail above 1,000: a jump of ~300 hours means a broken load, not normal source gaps.

{{ config(severity='error', warn_if='>0', error_if='>1000') }}

SELECT timestamp_utc, bidding_zone
FROM {{ ref('fct_fundamentals_hourly') }}
WHERE is_imputed