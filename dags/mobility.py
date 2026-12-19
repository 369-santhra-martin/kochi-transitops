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
    def recover_partition(path):
        from contextlib import closing

        from airflow.sdk import get_current_context

        from pipelines.store import open_store, repair_positions

        # Explicit manual approval only, scoped to the logical day.
        ctx = get_current_context()
        if (
            ctx["dag_run"].conf.get("approve_repair_for")
            == ctx["data_interval_start"].to_date_string()
        ):
            with closing(open_store(path)) as db:
                repair_positions(db)
        return path

    @task
    def analytical_refresh(path):
        import os
        import subprocess

        python = os.getenv("TRANSIT_SPARK_PYTHON")
        if python:
            for target in dict.fromkeys([path, os.getenv("TRANSIT_SERVING_DB")]):
                if target:
                    subprocess.run(
                        [python, "-m", "pipelines.gold", "--db", target],
                        check=True,
                        timeout=300,
                        env={
                            **os.environ,
                            "SPARK_LOCAL_IP": "127.0.0.1",
                            "PYSPARK_PYTHON": python,
                            "PYSPARK_SUBMIT_ARGS": "--master local[2] --conf spark.ui.enabled=false pyspark-shell",
                        },
                    )
        return path

    @task
    def check_layers(path):
        from contextlib import closing

        from pipelines.store import open_store, reconcile

        with closing(open_store(path)) as db:
            result = reconcile(db)
            if (
                not result["matched"]
                or result["silver"] < 0.99 * result["bronze"]
                or result["bronze"] < 2880 * 36
            ):
                raise ValueError("Layer reconciliation failed")
            return result["silver"]

    @task
    def gate(count):
        from workflow import evaluate, quality_gate

        return {**quality_gate(evaluate()), "validated": count}

    gate(check_layers(analytical_refresh(recover_partition(ingest_day()))))


mobility()
