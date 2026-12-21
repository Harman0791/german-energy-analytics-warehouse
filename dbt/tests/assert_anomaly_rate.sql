-- An anomaly should be rare. Warn if more than 5% of a zone's hours are flagged:
-- that would mean the rule is flagging normal behaviour again
-- (the previous rule flagged about 50% of all hours).

{{ config(severity='warn') }}

SELECT
    bidding_zone,
    AVG(is_anomaly::int) AS anomaly_rate
FROM {{ ref('anomalies') }}
GROUP BY bidding_zone
HAVING AVG(is_anomaly::int) > 0.05