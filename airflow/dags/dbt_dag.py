"""
dbt-specific DAG for model runs and testing

This DAG can be triggered independently for dbt operations.
"""

from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.operators.bash import BashOperator
from airflow.models import Variable
import subprocess
import os

default_args = {
    'owner': 'data-engineering',
    'depends_on_past': False,
    'start_date': datetime(2024, 1, 1),
    'email_on_failure': True,
    'email_on_retry': False,
    'retries': 1,
    'retry_delay': timedelta(minutes=5),
}

dag = DAG(
    'dbt_operations',
    default_args=default_args,
    description='dbt model operations (run, test, snapshot, docs)',
    schedule_interval=None,  # Manual trigger only
    catchup=False,
    max_active_runs=1,
    tags=['dbt', 'data-warehouse'],
)

DBT_PROJECT_DIR = Variable.get('dbt_project_dir', '/opt/dbt')
DBT_PROFILES_DIR = Variable.get('dbt_profiles_dir', '/opt/dbt')

def run_dbt(**context):
    """Run dbt command."""
    cmd = context['params'].get('command', 'run')
    full_cmd = f"dbt {cmd}"
    env = os.environ.copy()
    env['DBT_PROFILES_DIR'] = DBT_PROFILES_DIR

    result = subprocess.run(
        full_cmd.split(),
        cwd=DBT_PROJECT_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=7200
    )

    if result.returncode != 0:
        raise Exception(f"dbt failed: {result.stderr}")

    return result.stdout

# dbt run
dbt_run = PythonOperator(
    task_id='dbt_run',
    python_callable=run_dbt,
    params={'command': 'run'},
    dag=dag,
)

# dbt test
dbt_test = PythonOperator(
    task_id='dbt_test',
    python_callable=run_dbt,
    params={'command': 'test'},
    dag=dag,
)

# dbt snapshot
dbt_snapshot = PythonOperator(
    task_id='dbt_snapshot',
    python_callable=run_dbt,
    params={'command': 'snapshot'},
    dag=dag,
)

# dbt docs generate
dbt_docs = PythonOperator(
    task_id='dbt_docs_generate',
    python_callable=run_dbt,
    params={'command': 'docs generate'},
    dag=dag,
)

# dbt source freshness
dbt_freshness = PythonOperator(
    task_id='dbt_source_freshness',
    python_callable=run_dbt,
    params={'command': 'source freshness'},
    dag=dag,
)

# Dependencies
dbt_run >> dbt_test >> dbt_snapshot >> dbt_docs >> dbt_freshness