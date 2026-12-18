WITH candidates AS (
  SELECT route_id, ingest_sec - event_sec AS lag_s, delay,
         ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY source_offset) AS delivery
  FROM `transitops_check.validation_batch`
  WHERE load_day = DATE 'LOAD_DATE'
    AND provenance = 'synthetic' AND ingest_sec >= event_sec
    AND event_id IS NOT NULL AND lat BETWEEN -90 AND 90 AND lon BETWEEN -180 AND 180
    AND passengers BETWEEN 0 AND capacity
)
SELECT route_id, COUNT(*) AS events, SUM(lag_s) AS lag_sum, SUM(delay) AS delay_sum,
       SUM(CASE WHEN delay > 180 THEN 1 ELSE 0 END) AS delayed, MAX(lag_s) AS peak_lag
FROM candidates WHERE delivery = 1
GROUP BY route_id ORDER BY route_id
