# Local runner guide

Start in the repository root with Python 3.12. The optional environments below isolate conflicting Python dependencies. These commands need no Google project. Keep the emulator bound to loopback. Use separate databases for the web simulator, archives, subscriptions and Airflow partitions.

## Ordered archive

```sh
mkdir -p work
python -m pipelines.replay generate --ticks 40 > work/events.ndjson
python -m pipelines.replay replay --input work/events.ndjson --db work/archive.db
python -m pipelines.replay replay --input work/events.ndjson --db work/archive.db
```

The second run verifies each original line at its original offset. A conflicting payload or gap rolls back the batch. For continuous NDJSON, use `python -m pipelines.replay generate --ticks 0 --pace 4`. Start and seed are configurable. Event identity is seed, tick and vehicle. Use independent logs for different scenarios.

The watermark is the maximum valid event time seen so far minus 120 seconds. New events in windows ending at or before this watermark go to the local DLQ. Duplicates cannot contribute twice. Use the offset to join dlq with bronze. After reviewing the corrected single-line envelope, run `python -m pipelines.replay recover --input work/corrected.ndjson --db work/archive.db --offset 17` with the actual offset. This explicitly permits backfilling a closed bucket. Existing event identities cannot be changed. Corrections and original rows are retained.

## Beam and Pub/Sub

```sh
python -m venv work/beam
work/beam/bin/python -m pip install apache-beam==2.78.0 google-cloud-pubsub==2.44.1
work/beam/bin/python beam_pipeline.py --runner DirectRunner --input work/events.ndjson --output work/beam-out
work/beam/bin/python -m tests.beam_local
```

In another cloud terminal, start the local Google Cloud SDK Pub/Sub emulator with `gcloud beta emulators pubsub start --host-port=127.0.0.1:8681 --project=kochi-local`. The standalone SDK component also works via `work/platform/pubsub-emulator/bin/cloud-pubsub-emulator --host=127.0.0.1 --port=8681` when extracted under work. Java 21 was tested. The following clients force the local emulator address.

```sh
work/beam/bin/python -m pipelines.replay emulator --input work/events.ndjson --db work/em.db
work/beam/bin/python -m tests.pubsub_local
```

The first exercise uses the dedicated offline subscription. Use a fresh emulator without a pending backlog. Consumption commits before acknowledgement. Repeat publication creates fresh delivery offsets but preserves unique Silver facts. The second exercise creates isolated emulator channels, verifies both streaming sinks and cleans them up. Beam reads event_ms as epoch milliseconds, assigns payload event time, emits cumulative per-route five-minute panes and accepts updates for 120 seconds after window end. A downstream consumer must upsert by route and window, taking the highest pane index within a run. Do not sum panes. DirectRunner uses wall-clock source watermarks. Use bounded input for historical archives. The raw archive is the recovery source for expired Beam data.

For a separately authorised Dataflow project the entry point accepts --subscription, --output and --dead-letter-topic as full resource names, plus Beam runner options including --setup_file ./setup.py. A GCP-enabled Beam SDK, staging bucket, private workers, least-privilege identity and enabled services would be required. No cloud launch is part of these checks.

## Integrated console

Build the frontend and install the base requirements as described in README. Set up the Beam environment and emulator above and Spark environment below. Use an unused database path for the initial 120-tick run.

```sh
work/beam/bin/python -m pipelines.integrated --db work/live.db --ticks 120
SPARK_LOCAL_IP=127.0.0.1 PYSPARK_PYTHON=$PWD/work/spark/bin/python PYSPARK_SUBMIT_ARGS='--master local[2] --conf spark.ui.enabled=false pyspark-shell' work/spark/bin/python -m pipelines.gold --db work/live.db
TRANSIT_MODE=integrated TRANSIT_DB=work/live.db python -m uvicorn backend.api:app --host 127.0.0.1 --port 8770
```

From another terminal, check the fixed batch before changing playback.

```sh
npm install --prefix work/axe axe-core@4.10.3
python -m tests.console --axe
python -m tests.lifecycle
work/beam/bin/python -m pipelines.integrated --db work/live.db --follow
```

Follow mode applies pause and 1, 2 or 4 ticks per batch between commits. Stop with Ctrl+C. A graceful exit clears the heartbeat. A crash can take 30 seconds to show as idle. Restart with the same path to finish pending work before a queued pause. Rerun the Spark command for changed windows. A bounded invocation adds another batch even when continuous playback is paused.

## Spark and Airflow

```sh
python -m venv work/spark
work/spark/bin/python -m pip install pyspark==4.0.1
SPARK_LOCAL_IP=127.0.0.1 PYSPARK_SUBMIT_ARGS='--master local[2] --conf spark.ui.enabled=false pyspark-shell' work/spark/bin/python spark_batch.py work/events.ndjson work/spark-out
```

Use an unused output directory per partition. Spark rejects overwrites. The standalone job accepts input and output URIs with the corresponding Hadoop connector on a Dataproc cluster. It computes whole-input route summaries, separate from the Beam window stream.

```sh
python -m venv work/air
work/air/bin/python -m pip install apache-airflow==3.1.7
export AIRFLOW_HOME=$PWD/work/airflow AIRFLOW__CORE__LOAD_EXAMPLES=False
export AIRFLOW__CORE__DAGS_FOLDER=$PWD/dags PYTHONPATH=$PWD
export TRANSIT_PARTITIONS=$PWD/work/partitions
mkdir -p "$TRANSIT_PARTITIONS"
work/air/bin/airflow db migrate
export TRANSIT_SPARK_PYTHON=$PWD/work/spark/bin/python
# Set TRANSIT_SERVING_DB to the absolute path of an initialized integrated store to refresh it too.
work/air/bin/airflow dags test kochi_mobility 2026-03-21
# Only after approving the synthetic GPS repair for this date
work/air/bin/airflow dags test kochi_mobility 2026-03-21 --conf '{"approve_repair_for":"2026-03-21"}'
work/air/bin/airflow dags test kochi_mobility 2026-03-21
```

The daily DAG selects the UTC interval start, replays 2,880 ticks into a date-specific file, reconciles all three layers with a 99% acceptance floor and then checks the legacy benchmark. Repeat a logical date to verify replay. For historical dates use the Airflow backfill interface with one active run and shared persistent storage. Automatic catchup is disabled.

## Warehouse and infrastructure

```sh
(cd dataform && npm ci && npx --no-install dataform compile)
terraform -chdir=gcp init -backend=false
terraform -chdir=gcp validate
```

The Dataform default project is a placeholder. gcp/warehouse.sql defines the landing schema. Populate source_offset and UTC event_day during loading. The fact and Gold transformations use inclusive fromDate and toDate variables for partition pruning. Include the affected event dates when processing late corrections. Keys include the partition date, with stable event day assumed. Dimension snapshots and generated assertions can scan more data. Check query plans and bytes before any authorised run. The templates define internal-only Cloud Run ingress and three Pub/Sub channels without public IAM grants. Cloud Run would require a trusted host configuration, durable shared storage and a separate scheduler before service use. Validation never applies Terraform.

## Investigation providers

```sh
python -m venv work/adk
work/adk/bin/python -m pip install google-adk==1.40.0
work/adk/bin/python -m tests.adk_local
python -m agents.evaluate
```

The local ADK test uses a scripted BaseLlm with the real in-memory runner. Seven stages cover triage, evidence retrieval, hypotheses, comparison, cause review, recommendations and structured resolution. Four tools supply metrics, history, observations and runbooks. Validation requires the full observed set, valid priority and all tool calls. The assistant renders reviewed text. Unsupported output fails closed. The offline mode implements lexical retrieval and intent-specific templates.

Gemini requires an explicit TRANSIT_MODEL value of gemini, GEMINI_MODEL beginning with gemini- and GOOGLE_API_KEY injected at runtime by a secret manager. Keep secrets out of Git, logs, browser storage, build arguments and the container image. The API environment would also need the ADK SDK. The optional --live evaluation sends evidence to the provider and can consume quota. Do not enable without separate authorisation and zero-cost verification. The evaluator reports exact-set accuracy, median latency and SDK token totals when available. The model sees shortlisted categories, so this measures grounded selection, not independent diagnostic discovery.

## Recovering a rejected Spark refresh

Pause continuous ingestion and wait for the current batch to commit. Inspect the Pipelines warning or the API fields `balance.reasons` and `balance.last_failure`. Check the vehicle capacities, Silver timestamps, duplicate keys and route counts for the affected interval. Recompute from Silver using the integrated Spark environment. The example covers the first simulated hour. Replace the UTC epoch bounds for other windows. The end is exclusive and a job covers at most one day.

```sh
SPARK_LOCAL_IP=127.0.0.1 PYSPARK_PYTHON=$PWD/work/spark/bin/python PYSPARK_SUBMIT_ARGS='--master local[2] --conf spark.ui.enabled=false pyspark-shell' work/spark/bin/python -m pipelines.gold --db work/live.db --start 1773804600 --end 1773808200
python -m unittest tests.test_integrated
```

An explicit interval includes previously published windows that have no new events. Confirm the warning clears, reconciliation succeeds and the affected rows show Spark. If a retry still fails, keep the prior snapshot and review the reported mismatch before enabling playback.
