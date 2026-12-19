# Local integration review

The synthetic Midnight Lagoon console runs locally with either a built-in simulator or a separate emulator and Beam worker. See the [architecture](docs/architecture.md), [operating guide](docs/runners.md) and [identity audit](docs/identity.md).

## Spark quality and console refinement

The original publisher accepted 180% occupancy and −99 seconds P95 in a reproduction. New regressions cover malformed, missing, nonfinite, negative and plausible but incorrect values, key completeness, rollback, independent Silver checks and recovery. Real local Spark republished 60 windows. The standalone export matched Silver counts, mean service delay, mean telemetry lag and weighted occupancy for all five routes.

On a copy of the integrated store, two offset replays each verified 4,323 existing records. GPS repair promoted three movements once. Silver and Gold reached 4,320 each with three suppressed duplicates. Spark refreshed 15 route windows and zero on retry. Chromium verified rejection, [SQL fallback](docs/quality-alert.png) after deliberate stored corruption and return to Spark after a valid refresh. The mobile failure state passed an additional axe scan.

## Verified results

| Check | Observed result |
| --- | --- |
| Python | 69 unit tests passed, including 11 integration tests covering report persistence across API restart, concurrent reads, retention, late arrivals, rollback and stale Spark rejection. |
| Emulator → Beam → SQLite → Spark → API → dashboard | 120 ticks produced 4,323 Bronze positions, 4,317 unique Silver events, three duplicates and three quarantined records. The 60 Spark route windows covered 4,317 events with zero mismatches. |
| Live local worker | Recovered a staged batch while paused, applied 2× playback, stopped gracefully, cleared its heartbeat and restarted. |
| Airflow local DAG tests | The 2026-03-21 partition validated 103,608 events. Approval recovered 72 GPS records. Replay held at 103,680 across 1,440 route windows. |
| Offline evaluation | Legacy workflow 30/30. Original detector 6/10 and extended rules 10/10 on the same cases. Seed 718197 gave 44/44 detection, hypothesis set and abstention matches, 64/64 supported references and zero false alarms on eight negatives. All 12 separately authored synthetic holdout cards passed. |
| ADK | Seven stages executed with a scripted provider and four observed tool calls. No live model inference, token usage or model accuracy was measured. The synthetic tests are project-authored. |
| Browser | Chromium workflows passed at 390, 1024 and 1440 px, including keyboard scrolling and saved reports. Axe reported zero WCAG 2.0/2.1 A/AA violations across eight views at each width. Automated scans cover selected states only. |
| Build and infrastructure | TypeScript and Vite build, network-disabled Docker smoke test, Terraform format and validation, and Dataform compilation passed. The current graph has four datasets and seven assertions. Docker and Terraform results are from the preceding integration review. |

## Operating limits

This single-user prototype uses local files and loopback services. The simulator and map are illustrative. Continuous ingestion uses bounded DirectRunner batches. Spark refresh runs separately. No hosted scheduler, managed pipeline, warehouse query, live model evaluation or cloud deployment was tested. Terraform was never applied. Hosted CI was skipped. No published history was rewritten.
