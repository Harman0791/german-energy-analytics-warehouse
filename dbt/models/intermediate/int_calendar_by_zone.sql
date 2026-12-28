-- Calendar per bidding zone: one row per date and zone.
-- Combines the weekend flag from dim_date with the national public holidays (seed),
-- so "non-working day" is defined once for the whole warehouse.

{{ config(materialized='table') }}

SELECT
    d.date,
    c.bidding_zone,
    d.is_weekend,
    (h.date IS NOT NULL)                   AS is_public_holiday,
    h.holiday_name,
    (d.is_weekend OR h.date IS NOT NULL)   AS is_non_working_day
FROM {{ ref('dim_date') }} d
CROSS JOIN {{ ref('dim_country') }} c
LEFT JOIN {{ ref('public_holidays') }} h
  ON  h.date = d.date
  AND h.bidding_zone = c.bidding_zone