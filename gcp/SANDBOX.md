# First cloud integration test (no billing required if eligible for BigQuery Sandbox)

This is a manual batch-load and read-only SQL smoke test, **not** a Dataflow, Spark, streaming, ADK or Vertex deployment. Never enable billing solely to run this test.

1. Sign into https://console.cloud.google.com/bigquery and select/create a personal sandbox project. Confirm billing is disabled. If Sandbox is not available, stop.
2. The `cloud_sample/` directory already contains a generated JSONL file, a JSON schema and expected results. Recreate with `python cloud_export.py` if desired.
3. Create a US multi-region dataset named `transitops_demo` in the sandbox. Use a fresh demo dataset; do not replace existing data.
4. Create table `events` from Upload, select `cloud_sample/data.jsonl`, format newline-delimited JSON, use the explicit schema from `cloud_sample/schema.json` (Edit as text). If using Cloud Shell with authenticated bq installed and these files uploaded, the equivalent is `bq --location=US load --source_format=NEWLINE_DELIMITED_JSON transitops_demo.events cloud_sample/data.jsonl cloud_sample/schema.json`. Run once against an empty table; repeating an append load duplicates rows.
5. Run `gcp/sandbox_verify.sql` in the same default project. Compare returned numeric values with `cloud_sample/expected.json`. Save query result and bytes processed. No need to share credentials.
6. Delete the demo table/dataset when finished. Sandbox quotas/expiration apply. Check actual eligibility at https://cloud.google.com/bigquery/docs/sandbox.

No cloud execution was possible in the build environment. A successful cloud smoke test must be recorded before claiming BigQuery execution on a resume.
