# Midnight Lagoon data flow

```mermaid
flowchart LR
  Sim[Seeded simulator] --> Out[SQLite outbox]
  Out --> Pub[Loopback Pub/Sub emulator]
  Pub --> Beam[Beam DirectRunner]
  Beam --> B[Bronze offsets]
  B --> S[Silver movements]
  B --> Q[Quarantine]
  Q -->|Approved repair| S
  S --> G[Gold route windows]
  S --> Spark[Local Spark]
  Spark -->|Validated windows| View[Serving view]
  G --> View
  View --> API[FastAPI]
  API --> UI[React dashboard]
  Air[Airflow day replay] --> Spark
```

## Commit and replay

One worker prepares a durable batch of 30-second ticks. Beam validates envelopes and combines repeat deliveries by offset in event-time windows. The writer compares every output with the staged input. One SQLite transaction updates Bronze, Silver, Gold, incidents, the timeline and checkpoint, clears the outbox and checks reconciliation. Acknowledgement follows commit. A crash before commit leaves the same batch for restart. Redelivery after commit checks the prior payload or its digest. A changed payload at a recorded position stops processing.

Each Bronze position contributes to one unique Silver movement, a suppressed duplicate (including duplicates discovered during repair), or an unresolved quarantine entry. Counts and sums of lag and delay must agree per route and five-minute window. Windows ending at or before the maximum event time minus 120 seconds are closed to ordinary late arrivals. Approved corrections can reopen a window. The original validation status remains visible.

Silver inserts invalidate affected Spark windows immediately. SQL supplies current counts and means while Spark recomputes approximate P95 delay and capacity-weighted occupancy. Publication compares the new totals with current Gold and rejects stale output. Each table row names its source. Airflow processes a separate daily archive and can refresh the serving file in the same run.

## Investigation and approval

```mermaid
flowchart TD
  Snapshot[Incident or latest checkpoint] --> Evidence[Metrics, history, samples and runbooks]
  Evidence --> Compare[Compare explanations and conflicting observations]
  Compare --> Report[Confidence, uncertainty and next checks]
  Report --> Log[Saved evidence and tool trace]
  Report --> Human[Operator review]
  Human -->|Explicit approval| Gate[Check current incident or paused offset]
  Gate --> Audit[Record acknowledgement or GPS repair]
```

Offline rules detect signals and rank runbooks. Confidence labels describe corroboration, not calibrated probabilities. Weak or conflicting evidence can trigger abstention. A report cannot change operational state. GET /api/investigations lists the latest 30 reports. Append the numeric ID to retrieve a saved snapshot. Storage retains up to 200 reports and excludes the free-text question. The approval log is separate.

The default retention horizon is 2,880 ticks. Expiry removes old timeline entries, reports, closed incidents and raw Silver payloads, replacing eligible Bronze payloads with digests. Identity keys, numeric facts, aggregates, unresolved quarantine and approval records remain. Monitor disk growth. Use a dedicated database per stream and one API process.

## Quality contract for route windows

Each key is a UTC five-minute start and a route with observed Silver movements. The publisher rejects duplicate, extra or missing keys, malformed rows and stale counts or sums. Within the publication transaction it independently calculates the following quantities from Silver and the vehicle dimension.

| Metric | Definition |
| --- | --- |
| Service delay | Seconds behind schedule. The table shows the arithmetic mean and P95. |
| Telemetry lag | Ingest time minus event time, in seconds. The change is the difference from the previous available route window's mean lag within the same UTC day. |
| Load | Sum of passengers divided by sum of capacity across observations. Must be finite and within [0, 1]. Absolute and relative tolerances are 1e-12. |
| P95 service delay | A nonnegative integer observed at the nearest rank ceil(0.95 × n). Spark accuracy 10,000 allows an observed rank within floor(n / 10,000) positions on either side. For these small windows the rank is exact. |

Dataform computes discrete service P95 using the ordered delays. The warehouse also retains a separate approximate P95 for telemetry lag. The standalone Spark export summarizes the entire input per route, while the dashboard groups by window. Warehouse definitions were compiled locally. Existing warehouse tables would need a schema migration and historical recalculation before use.

### Two failure states

* **Refresh rejected** means candidate validation failed. Rollback preserves the prior published rows and outstanding changes. The API reports the last failure separately because the retained data may still reconcile.
* **SQL fallback** means reconciliation found inconsistent persisted Spark rows. The dashboard hides all Spark metrics, marks reconciliation failed and serves the local Gold counts and means. Investigate the named interval and refresh it explicitly. [Mobile failure example](quality-alert.png)

Reconciliation rechecks persisted Spark windows against Silver during reads. This prioritizes integrity in a small local store. Read costs grow with history.
