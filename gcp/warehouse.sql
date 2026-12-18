-- BigQuery Standard SQL; run only in an authorized billing project.
-- Select a default project and replace the dataset name if needed.
CREATE SCHEMA IF NOT EXISTS transitops OPTIONS(location='US');
CREATE TABLE IF NOT EXISTS transitops.vehicle_events (
  run_id STRING NOT NULL, event_id STRING NOT NULL, route_id STRING,
  trip_id STRING, stop_id STRING, event_time TIMESTAMP NOT NULL,
  ingest_time TIMESTAMP NOT NULL, provenance STRING NOT NULL
) PARTITION BY DATE(event_time) CLUSTER BY route_id, trip_id
OPTIONS(partition_expiration_days=30, require_partition_filter=TRUE);
-- Execute over a bounded date range; simulated events must carry simulated provenance.
-- SELECT route_id, provenance, COUNT(DISTINCT event_id) AS events,
--   APPROX_QUANTILES(TIMESTAMP_DIFF(ingest_time,event_time,SECOND),100)[OFFSET(95)] AS p95_lag_s
-- FROM transitops.vehicle_events
-- WHERE DATE(event_time) BETWEEN @start_date AND @end_date
-- GROUP BY route_id, provenance;
