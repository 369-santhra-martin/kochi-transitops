"""Airflow 3 manual quality workflow; place repository root on PYTHONPATH."""
from datetime import datetime,timezone
from airflow.sdk import dag,task
@dag(dag_id='kochi_transitops_quality',start_date=datetime(2026,1,1,tzinfo=timezone.utc),schedule=None,catchup=False,tags=['synthetic','transitops'])
def quality():
    @task
    def evaluate_cases():
        from workflow import evaluate
        return evaluate()
    @task
    def check(result):
        from workflow import quality_gate
        return quality_gate(result)
    check(evaluate_cases())
quality()
