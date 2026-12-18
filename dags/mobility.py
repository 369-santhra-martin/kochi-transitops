"""Date-keyed synthetic partitions. Re-running a logical date is a verified replay."""

from datetime import datetime, timedelta, timezone

from airflow.sdk import dag, task


@dag(
    dag_id="kochi_mobility",
    start_date=datetime(2026, 3, 18, tzinfo=timezone.utc),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=2)},
)
def mobility():
    @task
    def ingest_day():
        import os
        from contextlib import closing
        from pathlib import Path

        from airflow.sdk import get_current_context

        from pipelines.mobility import BASE, batch
        from pipelines.store import append, encode, open_store

        day = get_current_context()["data_interval_start"].start_of("day")
        tick = (day.int_timestamp - BASE) // 30
        path = Path(os.environ["TRANSIT_PARTITIONS"]) / (day.to_date_string() + ".db")
        with closing(open_store(path)) as db, db:
            append(
                db,
                0,
                (encode(row) for t in range(tick, tick + 2880) for row in batch(t)),
            )
        return str(path)

    @task
    def reconcile(path):
        import sqlite3
        from contextlib import closing

        with closing(sqlite3.connect(path)) as db:
            bronze, accepted = db.execute(
                "SELECT COUNT(*),SUM(status='accepted') FROM bronze"
            ).fetchone()
            silver = db.execute("SELECT COUNT(*) FROM silver").fetchone()[0]
            gold = db.execute("SELECT SUM(events) FROM gold").fetchone()[0]
            if not (
                silver == accepted == gold
                and silver >= 0.99 * bronze
                and bronze >= 2880 * 36
            ):
                raise ValueError("Layer reconciliation failed")
            return silver

    @task
    def gate(count):
        from workflow import evaluate, quality_gate

        return {**quality_gate(evaluate()), "validated": count}

    gate(reconcile(ingest_day()))


mobility()
