-- Hourly price anomalies per bidding zone.
-- Each hour is compared with the SAME hour of day on the previous 28 days (current hour
-- excluded), so the normal daily profile and slow level shifts are not flagged.
-- The deviation is measured in standard deviations of that baseline, so the threshold
-- means the same in calm and in volatile periods.
-- Gap-filled hours (is_imputed) are never flagged.

{{ config(materialized='table') }}

WITH baseline AS (
    SELECT
        timestamp_utc,
        bidding_zone,
        date_local,
        hour_local,
        price_eur_mwh,
        is_imputed,
        AVG(price_eur_mwh)         OVER w AS baseline_avg,
        STDDEV_SAMP(price_eur_mwh) OVER w AS baseline_std,
        COUNT(*)                   OVER w AS baseline_days
    FROM {{ ref('fct_dayahead_prices') }}
    WINDOW w AS (
        PARTITION BY bidding_zone, hour_local
        ORDER BY timestamp_utc
        ROWS BETWEEN 28 PRECEDING AND 1 PRECEDING
    )
),

scored AS (
    SELECT
        *,
        -- floor of 5 EUR/MWh: avoids huge scores after flat periods (e.g. many 0-price hours)
        (price_eur_mwh - baseline_avg) / GREATEST(baseline_std, 5) AS z_score
    FROM baseline
    WHERE baseline_days = 28          -- the first 4 weeks have no full baseline
)

SELECT
    timestamp_utc,
    bidding_zone,
    date_local,
    hour_local,
    price_eur_mwh,
    ROUND(baseline_avg::numeric, 2)          AS baseline_avg,
    ROUND(baseline_std::numeric, 2)          AS baseline_std,
    ROUND(z_score::numeric, 2)               AS z_score,
    (NOT is_imputed AND ABS(z_score) > 3)    AS is_anomaly
FROM scored