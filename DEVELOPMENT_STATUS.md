# Kochi TransitOps development status

Branch `feat/mobility-operations` started at the verified remote main commit `08d624b`. Local application and integration work is ready for review. Live model and managed cloud validation remain pending. No resources were provisioned, billing changes made or public endpoints opened.

## Delivered

- React and TypeScript Midnight Lagoon console with eight views, moving schematic map, live charts, history, incident review, evidence traces, approval workflow and simulation controls.
- FastAPI and SQLite single-process runtime with seeded movements, operational anomalies, transactional checkpoints, raw records, dimensional facts, window summaries, quarantine and audited GPS repair.
- Bounded and continuous generation, historical replay, Pub/Sub emulator ingestion, Beam streaming, Spark batch processing, Airflow daily replay and quality gates, Dataform and BigQuery SQL, Terraform and a non-root container.
- Optional Gemini and ADK tool chain. The offline assistant retrieves evidence and applies deterministic rules. Hypotheses require operator investigation.
- Screenshots from Chromium for [overview](docs/overview.png), [phone](docs/mobile.png), [pipeline](docs/pipeline.png) and [investigation](docs/investigation.png). See the [README](README.md) and [runner guide](docs/runners.md) for reproduction.

## Results from this workspace

| Check | Observed result |
| --- | --- |
| Python 3.12.14 baseline | 43 tests and 30/30 legacy scenarios passed before editing |
| Final unit and API suite | 52 passed, including validation, checkpoint rollback, late recovery, identity conflicts, provider rejection and approval gates |
| Legacy quality gate | 30/30 exact matches, 25,330 inputs reconciled |
| Separate synthetic boundary and mixed-fault cases | Extended offline rules 10/10, v0.6 rules 6/10. Median 0.0275 ms and 0.00127 ms respectively in one run. No model tokens measured |
| Local ADK 1.40.0 | Four stages completed with scripted model, three tool calls and a validated final selection |
| SQLite, Pub/Sub emulator, Beam 2.78.0 and Spark 4.0.1 | 1,441 input messages, 1,439 unique valid events, one invalid position and one repeat. Spark wrote five Parquet route rows. A second broker delivery preserved 1,439 accepted events |
| Beam TestStream | Cumulative outputs 1 then 2, one reject. Duplicate and post-expiry input did not inflate counts |
| Streaming Pub/Sub emulator | DirectRunner consumed duplicate and malformed inputs, emitted a count of one and routed malformed bytes to quarantine |
| Airflow 3.1.7 | DAG test and same-date replay passed for 2026-03-19. 103,608 accepted, 72 rejected and 72 duplicates |
| Local performance probe | 10,808 pre-generated messages, 28,930 messages/s in one SQLite transaction, full replay after reopen. 100 sequential TestClient reads had 6.41 ms median and 9.32 ms p95 |
| Frontend and browser | TypeScript and Vite build passed. Chromium workflows passed at 390, 1024 and 1440 px. Also inspected in shared Chrome |
| Docker | Verified HTTP root and 36 vehicles through TestClient inside the final non-root image with networking disabled |
| Dataform and Terraform | Compiled four datasets and five assertions. Terraform 1.11.4 initialised without backend and validated. No queries or applies |
| GitHub Actions | Workflow updated. Hosted execution intentionally skipped for this private-repository review to avoid usage charges |

## Decisions, limits and next actions

1. The synthetic cases were written separately from the movement generator but are project-authored. The newer rules cover delay and crowding, explaining the four additional matches. No independent accuracy claim or live Gemini benchmark is possible from these results. A future authorised test should measure priority quality, latency and actual token consumption on independently labelled incidents.
2. The UI uses local SQLite. Pub/Sub, Beam, Spark and Airflow run as separate integration paths. DirectRunner holds distinct IDs per route/window and drops expired records. Keep raw input for backfills. A distributed implementation needs load testing, state sizing, durable shared checkpoints and replay-aware downstream upserts. Spark and the legacy Beam parser allow older envelopes and do not enforce every simulator-specific constraint.
3. Historical views show the recent hour. The database keeps growing while the simulator runs. Pause when idle. Add retention, user identity, access policies, audit protection, shared storage and concurrency tests before multi-user use. The simulator uses approximate coordinates, fixed corridors and injected lag. It cannot support travel decisions.
4. BigQuery execution, Dataflow, Dataproc, hosted orchestration and deployed IAM remain unverified. Before any such test, obtain explicit authorisation, review costs and establish an isolated project. Verify partition pruning and assertions with real job metadata. The local measurements are single-run observations, not service guarantees.
