-- Fact: hourly day-ahead price per bidding zone.
-- Grain: one row per timestamp_utc and bidding_zone.
-- Foreign keys: bidding_zone -> dim_country, date_local -> dim_date.
-- Includes source gaps filled in int_prices_hourly_filled (is_imputed = true)

{{ config(materialized='table') }}

SELECT
    timestamp_utc,
    bidding_zone,
    date_local,
    hour_local,
    price_eur_mwh,
    is_imputed
FROM {{ ref('int_prices_hourly_filled') }}