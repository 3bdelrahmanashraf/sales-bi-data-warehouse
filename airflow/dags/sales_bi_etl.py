"""
Sales BI Data Warehouse ETL Pipeline DAG

This DAG orchestrates the complete ETL pipeline:
1. Extract data from CRM, ERP, and flat files
2. Transform and clean data
3. Load to staging, dimensions, and facts
4. Run dbt models
5. Validate data quality with Great Expectations
6. Refresh marts
"""

from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.operators.bash import BashOperator
from airflow.operators.dummy import DummyOperator
from airflow.providers.postgres.operators.postgres import PostgresOperator
from airflow.utils.task_group import TaskGroup
from airflow.models import Variable
import logging

# Default arguments
default_args = {
    'owner': 'data-engineering',
    'depends_on_past': False,
    'start_date': datetime(2024, 1, 1),
    'email_on_failure': True,
    'email_on_retry': False,
    'retries': 1,
    'retry_delay': timedelta(minutes=5),
    'execution_timeout': timedelta(hours=2),
}

# DAG definition
dag = DAG(
    'sales_bi_etl',
    default_args=default_args,
    description='Sales BI Data Warehouse ETL Pipeline',
    schedule_interval='0 2 * * *',  # Daily at 2 AM
    catchup=False,
    max_active_runs=1,
    tags=['sales', 'bi', 'etl', 'data-warehouse'],
    doc_md=__doc__,
)

# Configuration
DBT_PROJECT_DIR = Variable.get('dbt_project_dir', '/opt/dbt')
DBT_PROFILES_DIR = Variable.get('dbt_profiles_dir', '/opt/dbt')
GE_PROJECT_DIR = Variable.get('ge_project_dir', '/opt/great_expectations')

# Helper functions
def run_dbt_command(**context):
    """Run dbt command with proper environment."""
    import subprocess
    import os

    cmd = context['params']['command']
    env = os.environ.copy()
    env['DBT_PROFILES_DIR'] = DBT_PROFILES_DIR

    result = subprocess.run(
        ['dbt'] + cmd.split(),
        cwd=DBT_PROJECT_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=7200
    )

    if result.returncode != 0:
        logging.error(f"dbt command failed: {result.stderr}")
        raise Exception(f"dbt command failed: {result.stderr}")

    logging.info(f"dbt output: {result.stdout}")
    return result.stdout

def run_great_expectations(**context):
    """Run Great Expectations checkpoint."""
    import subprocess
    import os

    checkpoint = context['params']['checkpoint']
    env = os.environ.copy()

    result = subprocess.run(
        ['great_expectations', 'checkpoint', 'run', checkpoint],
        cwd=GE_PROJECT_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=3600
    )

    if result.returncode != 0:
        logging.error(f"GE checkpoint failed: {result.stderr}")
        raise Exception(f"GE checkpoint failed: {result.stderr}")

    logging.info(f"GE output: {result.stdout}")
    return result.stdout

# Start task
start = DummyOperator(
    task_id='start',
    dag=dag,
)

# Extraction phase
with TaskGroup('extraction', dag=dag) as extraction_group:
    extract_crm = BashOperator(
        task_id='extract_crm',
        bash_command=f"""
            python -m src.etl.pipeline \
                --config {DBT_PROJECT_DIR}/config/pipeline.yaml \
                --phase extract \
                --source crm \
                --incremental true
        """,
        dag=dag,
    )

    extract_erp = BashOperator(
        task_id='extract_erp',
        bash_command=f"""
            python -m src.etl.pipeline \
                --config {DBT_PROJECT_DIR}/config/pipeline.yaml \
                --phase extract \
                --source erp \
                --incremental true
        """,
        dag=dag,
    )

    extract_files = BashOperator(
        task_id='extract_flat_files',
        bash_command=f"""
            python -m src.etl.pipeline \
                --config {DBT_PROJECT_DIR}/config/pipeline.yaml \
                --phase extract \
                --source flat_files \
                --incremental true
        """,
        dag=dag,
    )

    # Validate staging data quality
    validate_staging = PythonOperator(
        task_id='validate_staging',
        python_callable=run_great_expectations,
        params={'checkpoint': 'staging_checkpoint'},
        dag=dag,
    )

# Transformation phase
with TaskGroup('transformation', dag=dag) as transformation_group:
    # Run dbt staging models
    dbt_staging = PythonOperator(
        task_id='dbt_staging',
        python_callable=run_dbt_command,
        params={'command': 'run --select staging'},
        dag=dag,
    )

    # Run dbt dimension models
    dbt_dimensions = PythonOperator(
        task_id='dbt_dimensions',
        python_callable=run_dbt_command,
        params={'command': 'run --select dimensions'},
        dag=dag,
    )

    # Run dbt fact models
    dbt_facts = PythonOperator(
        task_id='dbt_facts',
        python_callable=run_dbt_command,
        params={'command': 'run --select facts'},
        dag=dag,
    )

    # Validate warehouse data quality
    validate_warehouse = PythonOperator(
        task_id='validate_warehouse',
        python_callable=run_great_expectations,
        params={'checkpoint': 'warehouse_checkpoint'},
        dag=dag,
    )

    # Run dbt snapshots for SCD2
    dbt_snapshots = PythonOperator(
        task_id='dbt_snapshots',
        python_callable=run_dbt_command,
        params={'command': 'snapshot'},
        dag=dag,
    )

# Mart refresh phase
with TaskGroup('mart_refresh', dag=dag) as mart_group:
    # Run dbt mart models
    dbt_marts = PythonOperator(
        task_id='dbt_marts',
        python_callable=run_dbt_command,
        params={'command': 'run --select marts'},
        dag=dag,
    )

    # Validate mart data quality
    validate_marts = PythonOperator(
        task_id='validate_marts',
        python_callable=run_great_expectations,
        params={'checkpoint': 'mart_checkpoint'},
        dag=dag,
    )

# Post-processing
with TaskGroup('post_processing', dag=dag) as post_group:
    # Refresh materialized views
    refresh_views = PostgresOperator(
        task_id='refresh_materialized_views',
        postgres_conn_id='warehouse',
        sql="""
            REFRESH MATERIALIZED VIEW CONCURRENTLY warehouse.mv_sales_summary;
            REFRESH MATERIALIZED VIEW CONCURRENTLY warehouse.mv_customer_360;
            REFRESH MATERIALIZED VIEW CONCURRENTLY warehouse.mv_inventory_status;
        """,
        dag=dag,
    )

    # Update table statistics
    analyze_tables = PostgresOperator(
        task_id='analyze_tables',
        postgres_conn_id='warehouse',
        sql="""
            ANALYZE warehouse.dim_customer;
            ANALYZE warehouse.dim_product;
            ANALYZE warehouse.dim_store;
            ANALYZE warehouse.dim_promotion;
            ANALYZE warehouse.fact_sales;
        """,
        dag=dag,
    )

    # Cleanup old partitions (if applicable)
    cleanup_partitions = BashOperator(
        task_id='cleanup_old_partitions',
        bash_command=f"""
            python -m src.etl.pipeline \
                --config {DBT_PROJECT_DIR}/config/pipeline.yaml \
                --phase cleanup \
                --retention-days 730
        """,
        dag=dag,
    )

# End task
end = DummyOperator(
    task_id='end',
    dag=dag,
)

# Dependencies
start >> extraction_group >> transformation_group >> mart_group >> post_group >> end

# Within extraction
extraction_group >> validate_staging

# Within transformation
[dbt_staging, dbt_snapshots] >> dbt_dimensions >> dbt_facts >> validate_warehouse

# Within mart refresh
dbt_marts >> validate_marts