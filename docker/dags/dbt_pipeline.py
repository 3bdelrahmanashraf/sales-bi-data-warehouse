"""
Sales BI Data Warehouse - dbt Pipeline DAG

This DAG orchestrates the dbt pipeline for the Sales BI Data Warehouse:
1. dbt seed - Load seed data
2. dbt run - Build all models (staging, dimensions, facts, marts, analytics)
3. dbt test - Run data quality tests
"""

from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator

# Default arguments
default_args = {
    'owner': 'data-engineering',
    'depends_on_past': False,
    'start_date': datetime(2024, 1, 1),
    'email_on_failure': False,
    'email_on_retry': False,
    'retries': 1,
    'retry_delay': timedelta(minutes=5),
}

# DAG definition
dag = DAG(
    'dbt_sales_bi_pipeline',
    default_args=default_args,
    description='Sales BI Data Warehouse - dbt Pipeline',
    schedule_interval='@daily',
    catchup=False,
    max_active_runs=1,
    tags=['dbt', 'data-warehouse', 'sales-bi'],
)

# Task 1: dbt seed
dbt_seed = BashOperator(
    task_id='dbt_seed',
    bash_command='/home/airflow/.local/bin/dbt seed --profiles-dir /opt/airflow/dbt --project-dir /opt/airflow/dbt --vars "{\"DB_HOST\": \"postgres\", \"DB_PORT\": \"5432\", \"DB_USER\": \"postgres\", \"DB_PASSWORD\": \"postgres\", \"DB_NAME\": \"warehouse\"}"',
    dag=dag,
    env={'PATH': '/home/airflow/.local/bin:/usr/local/bin:/usr/bin:/bin'},
)

# Task 2: dbt run
dbt_run = BashOperator(
    task_id='dbt_run',
    bash_command='/home/airflow/.local/bin/dbt run --profiles-dir /opt/airflow/dbt --project-dir /opt/airflow/dbt --vars "{\"DB_HOST\": \"postgres\", \"DB_PORT\": \"5432\", \"DB_USER\": \"postgres\", \"DB_PASSWORD\": \"postgres\", \"DB_NAME\": \"warehouse\"}"',
    dag=dag,
    env={'PATH': '/home/airflow/.local/bin:/usr/local/bin:/usr/bin:/bin'},
)

# Task 3: dbt test
dbt_test = BashOperator(
    task_id='dbt_test',
    bash_command='/home/airflow/.local/bin/dbt test --profiles-dir /opt/airflow/dbt --project-dir /opt/airflow/dbt --vars "{\"DB_HOST\": \"postgres\", \"DB_PORT\": \"5432\", \"DB_USER\": \"postgres\", \"DB_PASSWORD\": \"postgres\", \"DB_NAME\": \"warehouse\"}"',
    dag=dag,
    env={'PATH': '/home/airflow/.local/bin:/usr/local/bin:/usr/bin:/bin'},
)

# Task dependencies
dbt_seed >> dbt_run >> dbt_test