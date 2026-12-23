# Kochi TransitOps

Midnight Lagoon is a local command centre for 36 simulated vehicles on five illustrative corridors. Explore metro, water and bus movements, investigate pipeline incidents and replay quarantined GPS messages. All times in the UI are simulated IST. This personal prototype has no connection to an official service.

## Dashboard previews

**Operations command centre** — simulated vehicle movements, network KPIs and incident monitoring.

[![Midnight Lagoon operations console](docs/overview.png)](docs/overview.png)

| Pipeline health | Investigation assistant |
| --- | --- |
| [![Pipeline health dashboard showing processing stages, reconciliation and ingestion lag](docs/pipeline.png)](docs/pipeline.png) | [![Evidence-backed incident investigation assistant](docs/investigation.png)](docs/investigation.png) |

*Click any screenshot to view it at full resolution. All data shown is synthetic.*

[Mobile layout](docs/mobile.png) · [Integrated dashboard](docs/integrated.png) · [Verification and limitations](DEVELOPMENT_STATUS.md) · [Framework guide](docs/runners.md)

## Run in the cloud workspace

Python 3.12 and Node 24 are the tested versions. From the repository root, a fresh environment needs the following one-time setup. Package downloads need network access. The built application, fonts, map, data and rules then work offline.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
(cd frontend && npm ci && npm run build)
python -m uvicorn backend.api:app --host 127.0.0.1 --port 8765 --no-access-log
```

Open http://127.0.0.1:8765 in the same workspace. Use one server process and one worker. The API serves the production bundle. TRANSIT_DB defaults to lagoon.db. Use a separate new path for a fresh simulation or :memory: for an ephemeral run. The server seeds 116 ticks once and resumes a persistent cursor on restart.

For a container, build with `docker build -t kochi-local:dev .` and run with `docker run --rm -p 127.0.0.1:8765:8080 -v kochi-data:/data kochi-local:dev`. With a managed TLS proxy, add `--secret id=ca,src=/etc/ssl/certs/ca-certificates.crt` to the build to mount the trusted CA bundle only during package installation. The image runs offline as UID 10001. It excludes model SDKs, keys, development data and cloud tools.

## Walkthrough

1. Select a mode on the map to toggle it. Inspect a vehicle's simulated coordinates, next arrival and occupancy. Zoom before dragging. The cards and incident feed always cover the entire network.
2. In Settings choose Telemetry lag. Let one tick pass, then pause. Open an incident and ask about evidence, recurrence or next steps. Expand the trace to inspect the actual tool inputs. Acknowledge a reviewed incident in Incidents. It closes when the condition clears.
3. Choose Missing GPS, resume until a record fails validation, then open Data quality. Pause and review the repair. Approval reconstructs missing longitude from the seed, writes an audit row and promotes the corrected record once. Bronze counts and historical observations retain original failures.
4. Compare the last hour in Analytics. The latest five-minute bucket can be incomplete. On-time means a delay at or below 180 seconds. Delay incidents require over 300 seconds, crowding over 92% occupancy and freshness over 120 seconds of ingest lag.

## Integrated pipeline

[Architecture and recovery diagrams](docs/architecture.md) · [Integrated dashboard](docs/integrated.png) · [Mobile investigation](docs/mobile-investigation.png)

Follow the [integrated run instructions](docs/runners.md#integrated-console) to process synthetic messages through the local Pub/Sub emulator, Beam and Spark. Check Pipelines for reconciliation and the source of each route window. An idle worker leaves the latest committed batch available for inspection. Settings queue changes for continuous playback.

### Reading the route table

Service delay compares operation with the schedule. Telemetry lag measures delivery time. Load uses total passengers divided by total observed capacity. Select a vehicle to highlight its route or filter Analytics by corridor. Expand an investigation to compare support, counterevidence and confidence.

A rejected refresh keeps the previous valid results. If stored analytics fail verification, the console hides the suspect Spark fields and displays a [quality warning](docs/quality-alert.png). See the [validation contract](docs/architecture.md#quality-contract-for-route-windows) and [recovery steps](docs/runners.md#recovering-a-rejected-spark-refresh).

## Architecture

- **frontend/src** contains the React and TypeScript views, inline SVG charts and custom schematic map. No map API, CDN or real GPS is involved.
- **backend/api.py** runs the simulator by default and reads external batches in integrated mode. GET /api/state returns the last 120 observations, 60 recent windows and up to 60 incidents. POST /api/control changes future ticks. POST /api/investigate saves a report for retrieval from Investigation history. POST /api/approve records acknowledgement or performs a checkpoint-bound repair. JSON requests require the X-Transit header set to console. The host allowlist and same-origin controls are for an isolated workspace. There is no multi-user authentication.
- **pipelines** separates seeded telemetry from storage and replay. A SQLite transaction covers the offset, Bronze envelope, deduplicated Silver movement fact, Gold route window and incident timeline. The shared dimensions are dim_route and dim_vehicle. Latency is measured from synthetic ingest and event timestamps. Wall-clock processing time is a different metric.
- **agents** ranks applicable runbooks by token overlap, retrieves preceding incidents and operational evidence, and renders reviewed hypotheses. The local assistant handles bounded intents and follows the selected incident. The optional seven-stage ADK workflow calls tools and selects a priority from allowed findings. Model prose never triggers writes. See the [runner guide](docs/runners.md) for the evaluation boundary.
- **dags**, **dataform** and **gcp** contain the daily backfill, warehouse graph and private infrastructure templates. Airflow can refresh Spark results in the same SQLite store used by the console.

## Tests

```sh
python -m unittest discover -v
python workflow.py
python -m agents.evaluate
python -m agents.challenge --seed 718197
python -m tests.holdout
python -m tests.performance
python -m pip install playwright
# Only if Chromium is unavailable in the workspace
python -m playwright install chromium
python -m tests.browser
```

The browser suite uses an isolated in-memory server on port 8766. Add --capture to refresh the screenshots. The GitHub workflow runs offline application checks, compiles Dataform and exercises Chromium. It has read-only repository permissions and no deployment step.

The [archived v0.6 notes](docs/v0.6.md) preserve the earlier CLI, feed attribution, synthetic benchmarks and demo entry points. Their descriptions of dependency availability, Docker and roadmap status are historical.
