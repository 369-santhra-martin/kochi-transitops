SELECT COUNT(*) AS row_count, COUNT(DISTINCT event_id) AS unique_count,
       SUM(ingest_sec-event_sec) AS lag_sum
FROM `transitops_demo.events` WHERE provenance='synthetic';
