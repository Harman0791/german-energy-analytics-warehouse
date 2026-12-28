-- Average day-ahead price per year and bidding zone:
--   * weekdays vs weekends (weekend flag from dim_date)
--   * working days vs non-working days (weekends + national public holidays,
--     from int_calendar_by_zone)
-- The calendar is defined once in the warehouse instead of in each mart.

{{ config(materialized='view') }}

WITH prices AS (
    SELECT
        d.year,
        p.bidding_zone,
        p.price_eur_mwh,
        d.is_weekend,
        c.is_non_working_day
    FROM {{ ref('fct_dayahead_prices') }} p
    JOIN {{ ref('dim_date') }} d
      ON d.date = p.date_local
    JOIN {{ ref('int_calendar_by_zone') }} c
      ON  c.date = p.date_local
      AND c.bidding_zone = p.bidding_zone
),

by_day_type AS (
    SELECT
        year,
        bidding_zone,
        AVG(price_eur_mwh) FILTER (WHERE NOT is_weekend)         AS weekday_price,
        AVG(price_eur_mwh) FILTER (WHERE is_weekend)             AS weekend_price,
        AVG(price_eur_mwh) FILTER (WHERE NOT is_non_working_day) AS working_day_price,
        AVG(price_eur_mwh) FILTER (WHERE is_non_working_day)     AS non_working_day_price
    FROM prices
    GROUP BY year, bidding_zone
)

SELECT
    year,
    bidding_zone,
    ROUND(weekday_price::numeric, 2)          AS avg_weekday_price,
    ROUND(weekend_price::numeric, 2)          AS avg_weekend_price,
    ROUND((100 * (1 - weekend_price / NULLIF(weekday_price, 0)))::numeric, 1)
                                              AS weekend_discount_pct,
    ROUND(working_day_price::numeric, 2)      AS avg_working_day_price,
    ROUND(non_working_day_price::numeric, 2)  AS avg_non_working_day_price,
    ROUND((100 * (1 - non_working_day_price / NULLIF(working_day_price, 0)))::numeric, 1)
                                              AS non_working_discount_pct
FROM by_day_type