# No-billing warehouse validation

The local preparation requires no account. In the repository run

```sh
python -m gcp.sandbox --output work/sandbox
(cd dataform && npm ci && npx --no-install dataform compile)
```

The generator caps the export at 120 ticks, validates the projection against local Silver, and emits explicit schema, NDJSON, a single-partition SELECT and expected route totals. It partitions on UTC load day to avoid expiration of old simulated event dates. Only the date literal syntax and table reference are adapted for SQLite. Upload bytes measure file size, not query cost. Dataform compilation is local. The managed incremental graph uses MERGE, which is unsupported in Sandbox. The SELECT reproduces the relevant deduplication, validation and aggregation without DML or streaming inserts.

## Optional account boundary

Only proceed with separate authorisation and an eligible project showing **Sandbox** with no billing account. Sign in directly at https://console.cloud.google.com/bigquery and check https://cloud.google.com/bigquery/docs/sandbox for current eligibility, quotas and expiration. Stop on any payment, API activation or billing prompt. No credentials belong in this repository or chat. A qualifying Sandbox has no charge within its limits. A billed project can charge for queries, storage and compute and is outside this workflow.

1. Use a new US dataset transitops_check in the confirmed Sandbox. Stop if the name exists. With an already authenticated bq CLI in that project, the equivalent batch path is below. Verify project selection first. Do not use an existing table or append a second load.
2. Create the empty partitioned table from the generated schema and load the bounded file. For the console alternative use Create table → Upload → newline delimited JSON, edit schema as text and select daily load_day partitioning.
3. Estimate bytes via dry run or the console validator. Require an estimate within remaining free quota and the 20 MiB ceiling below. BigQuery minimum billing increments can exceed the raw payload. Save the JSON result only after confirming eligibility. Compare all five corridors with the local oracle.

```sh
bq --location=US mk --dataset transitops_check
bq --location=US mk --table --time_partitioning_field=load_day --time_partitioning_type=DAY --require_partition_filter=true transitops_check.validation_batch work/sandbox/schema.json
bq --location=US load --source_format=NEWLINE_DELIMITED_JSON transitops_check.validation_batch work/sandbox/batch.jsonl work/sandbox/schema.json
bq --location=US query --use_legacy_sql=false --dry_run < work/sandbox/check.sql
bq --location=US --format=json query --use_legacy_sql=false --maximum_bytes_billed=20971520 < work/sandbox/check.sql > work/sandbox/result.json
python -m gcp.sandbox --compare work/sandbox/result.json
```

4. Record estimated and actual bytes, project mode, date and reconciliation. Delete only the table created for this test and then the empty test dataset in the BigQuery console. Never recursively remove a shared dataset. Sandbox tables expire automatically under current service restrictions.

No Terraform, Dataform execution, service accounts, buckets or managed workers are part of this exercise. The older cloud_export.py fixture and sandbox_verify.sql remain a separate simple smoke test.
