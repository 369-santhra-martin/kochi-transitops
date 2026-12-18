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
