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

-- Landing contract for the Dataform graph. Derive UTC event_day and source_offset
-- at load time. Keep original envelopes in the local archive for remediation.
CREATE TABLE IF NOT EXISTS transitops.bronze (
  event_day DATE NOT NULL, source_offset INT64 NOT NULL, event_id STRING,
  vehicle_id STRING, route_id STRING, mode STRING, provenance STRING,
  event_sec INT64, ingest_sec INT64, passengers INT64, capacity INT64,
  delay INT64, lat FLOAT64, lon FLOAT64
) PARTITION BY event_day CLUSTER BY route_id, vehicle_id
OPTIONS(require_partition_filter=TRUE,partition_expiration_days=30);
