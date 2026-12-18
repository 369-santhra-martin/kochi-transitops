# Kochi TransitOps v0.6 — local prototype

Goal: GCP data engineering with AI-assisted incident diagnosis. Current implementation is a free, offline SQLite/Python prototype, NOT a live transit service or completed GCP deployment.

## Run (Python 3.10+)
```
python -m unittest discover -v
python pipeline.py demo
python pipeline.py report
python app.py
```
Browse http://127.0.0.1:8001. The browser demo regenerates a four-event synthetic schedule. CLI uses a persistent transit.db. Scenarios are intentionally scripted, not a held-out benchmark. The deterministic baseline is not AI.

## Public feed import
```
python pipeline.py download historical raw_kochi.zip
python pipeline.py ingest raw_kochi.zip --source https://jungle-bus.github.io/KochiTransport/ --mode historical_schedule
python pipeline.py replay FEED_HASH --scenario duplicates
```
Download was blocked in the build environment; use an accessible network or manually obtain the ZIP. Historical KochiTransport data is ODbL: Jungle Bus © OpenStreetMap contributors (https://jungle-bus.github.io/KochiTransport/). Do not imply historical schedules represent current service. Official Metro source: https://corporate.kochimetro.org/open-data ; live endpoint remains unverified. `download metro` targets the older static ZIP documented by Transitland. Verify licence and dates before use. The importer checks core IDs/coordinates and references; it does not implement full GTFS validation, service calendars, frequency trips or GTFS-RT protobuf. Replay creates simulated events from timetables, not historical observed GPS.

## AI and cloud
`gemini.generate(task,evidence)` is an optional Gemini Developer API adapter; set GEMINI_API_KEY and GEMINI_MODEL only if desired. It is not called by the app; mock tests only, no live API validation. Never commit credentials. `gcp/warehouse.sql` is a proposed partitioned warehouse schema, unexecuted. No billing resources created. CI configuration is provided but not run on GitHub.

Next: real GTFS audit; real feed if available; Beam streaming + Pub/Sub; Spark backfills; Airflow; BigQuery cloud integration; Gemini/ADK evidence tools; independently authored incident evaluation; monitoring and cost benchmarks. Do not claim these as implemented.

## v0.3 — evidence-based investigation

Run `python investigator.py --demo --db demo.db` to create and investigate five simulated scenarios. Run `python investigator.py --db demo.db --run-id RUN_ID` to investigate an existing run. The investigator reads stored metrics and route aggregates, not the expected scenario label. It preserves simultaneous findings and refuses unknown runs. This is a rule-based baseline, not verified causal inference or an ADK agent.

`python event_ingest.py sample_events.ndjson --run-id sample --db demo.db` exercises a separate local NDJSON consumer. It validates fields, quarantines invalid records, deduplicates event IDs and detects out-of-order arrivals within a single invocation. The late-arrival counter is not a persisted watermark or Apache Beam streaming implementation. Use unique run IDs for independent input batches; reject line numbers are scoped to a run. `--ai` on investigator.py optionally requests a Gemini explanation using GEMINI_API_KEY and GEMINI_MODEL. Live calls are not tested; do not enable unless your account's free usage has been checked.

`python app.py` displays the investigation evidence for synthetic scenarios. Actual datasets and GCP services are not verified. Historical source: https://jungle-bus.github.io/KochiTransport/KochiTransport.zip (historical schedules, not live GPS); KMRL portal: https://corporate.kochimetro.org/open-data. Preserve upstream attribution and terms before redistributing data.

## v0.4 — Synthetic benchmark and runner prototypes

No cloud account required. Python 3.12+ (standard library) for core local paths.

```sh
python -m unittest discover -v
python synthetic.py --benchmark --events 10000
python synthetic.py --scenario combined --events 10000 --output events.ndjson
python demo_ui.py # http://127.0.0.1:8001 (stop app.py first if running)
```

All routes, GPS coordinates, vehicle IDs and events are fictional. The three mode names are inspired by Kochi. The detector consumes actual generated NDJSON, while the simulated heartbeat is supplied by the scenario. Benchmark ground truth is authored by this project, not independent. The SQLite consumer does not validate coordinates or maintain production watermarks. See `synthetic_benchmark.json` for results; wall-clock throughput varies by machine.

Optional framework drafts (dependencies unavailable in the build environment, not runtime tested):

```sh
python -m pip install apache-beam
python beam_pipeline.py --input events.ndjson --output beam-out --runner DirectRunner
python -m pip install pyspark
python spark_batch.py events.ndjson spark-out
```

Beam runs bounded replay with five-minute event-time windows and deduplication within each window; it is not a live Pub/Sub pipeline. Spark computes batch per-route metrics and writes Parquet. Neither is benchmarked. GCP SQL remains a draft. Gemini is optional; no live LLM call was performed. Existing v0.3 UI remains available as `app.py`. No cloud provisioning is performed.

## v0.5 — tool-based investigation and deployment preparation

- `python adk_agent.py` runs read-only tools offline and emits a JSON trace; it is not an LLM. `python workflow.py` runs a reproducible quality gate. `python -m unittest discover -v` runs regression tests.
- Optional Google ADK: install `requirements-agent.txt` in a separate virtual environment, configure `GOOGLE_API_KEY` and `GEMINI_MODEL` for an eligible Developer API model, then run `python adk_agent.py --live`. No credentials are bundled. Live output remains unverified; do not run against a paid account without reviewing costs.
- Optional Airflow 3: install with official version-specific constraints in a separate environment. Put this repository on PYTHONPATH and configure Airflow's DAG folder to `dags/`. Manually trigger the quality DAG. The Python tasks are tested locally; actual Airflow runtime is not.
- Dockerfile packages the offline browser UI, not the live agent. `docker build -t portfolio-demo .` then `docker run --rm -p 8080:8080 portfolio-demo`. Terraform in `gcp/cloud_run.tf` is an optional private Cloud Run service template; supply a prebuilt image, project, region and existing least-privilege service account. No public IAM grant; scale to zero and max one instance are not cost caps. Review `terraform plan` and billing before applying; destroy after testing. No cloud resources have been provisioned.
- Framework integrations and container/Terraform deployment are not runtime-verified in this environment. Synthetic data only; prior local benchmark results are not independent model quality metrics.

## v0.6 — Local validation and external integration handoff

`python stream_engine.py --events 10000` runs transactional offset checkpoints, replay, dedupe and event-time windows in SQLite. `python grounded_report.py` renders only known findings and reviewed runbook text. Optional `--live` requests model selection, rejects unsupported outputs. Not a distributed streaming benchmark or proven root cause.

Run `python demo_ui.py` for the updated offline interface, `python -m unittest discover -v` for regression tests and `python cloud_export.py` for the BigQuery sandbox input. See `gcp/SANDBOX.md` for no-billing smoke-test instructions. Framework runtimes and cloud authentication remain unverified; no resources provisioned. See `validation.txt` for actual test logs.
