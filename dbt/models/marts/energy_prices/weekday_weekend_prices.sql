-- Average day-ahead price on weekdays vs weekends, per year and bidding zone.
-- The calendar (year, weekend flag) comes from dim_date, so there is one definition
-- of "weekend" in the warehouse instead of recalculating it in each mart.

{{ config(materialized='view') }}

WITH by_day_type AS (
    SELECT
        d.year,
        p.bidding_zone,
        AVG(p.price_eur_mwh) FILTER (WHERE NOT d.is_weekend) AS weekday_price,
        AVG(p.price_eur_mwh) FILTER (WHERE d.is_weekend)     AS weekend_price
    FROM {{ ref('fct_dayahead_prices') }} p
    JOIN {{ ref('dim_date') }} d
      ON d.date = p.date_local
    GROUP BY d.year, p.bidding_zone
)

SELECT
    year,
    bidding_zone,
    ROUND(weekday_price::numeric, 2)                                   AS avg_weekday_price,
    ROUND(weekend_price::numeric, 2)                                   AS avg_weekend_price,
    ROUND((100 * (1 - weekend_price / NULLIF(weekday_price, 0)))::numeric, 1)
                                                                       AS weekend_discount_pct
FROM by_day_type